"""Approved output boundaries shared by CLI, worker and GUI publication.

Windows operations hold directory handles through sensitive reads and writes.
Other platforms recheck the approved paths. Outputs use exclusive creation.
"""
import os
import json
import stat
import time
import uuid
from collections import Counter
from contextlib import contextmanager, ExitStack
from pathlib import Path, PureWindowsPath

_REPARSE_POINT = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
_WINDOWS_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'} | {
    prefix + digit for prefix in ('COM', 'LPT') for digit in '123456789¹²³'
}


def absolute_path(value):
    """Preserve lexical ancestors so reparse points are checked before resolve."""
    raw = os.fspath(value)
    if not isinstance(raw, str) or not raw or '\x00' in raw:
        raise ValueError('Invalid empty or NUL-containing path')
    if os.name == 'nt' and raw.replace('/', '\\').startswith(('\\\\?\\', '\\\\.\\')):
        raise ValueError('Windows device paths are not supported')
    path = Path(os.path.abspath(raw))
    if os.name == 'nt':
        for part in path.parts[1:]:
            if (':' in part or part.endswith((' ', '.'))
                    or part.split('.')[0].rstrip(' ').upper() in _WINDOWS_RESERVED):
                raise ValueError('Device names, alternate streams and ambiguous Windows paths are not supported')
    return path


def mesh_source_root(source):
    if source.is_dir():
        return source
    if source.suffix.lower() == '.nif' and source.is_file():
        return source.parent
    raise ValueError('请选择 NIF 文件或目录 / Select a NIF file or a folder')


def mesh_library_root(directory):
    ancestors = (*reversed(directory.parents), directory)
    for parent in ancestors:
        if parent.name.casefold() == 'meshes':
            return parent
    return None


def mesh_export_boundary(output_root, source_root):
    boundary = OutputBoundary(output_root, source_root)
    library = mesh_library_root(source_root)
    if library:
        data = library.parent
        reserved = (library, data / 'materials', data / 'textures')
        if any(boundary.output_root.is_relative_to(folder) for folder in reserved):
            raise ValueError('请选择源游戏资源树之外的输出目录 / Choose an output outside the source game asset folders')
    return boundary


def plan_mesh_paths(paths, source_root, output_root):
    """Map approved sources into a mod layout before any parallel writes."""
    existing_root = mesh_library_root(source_root)
    prefix = Path() if output_root.name.casefold() == 'meshes' else Path('meshes')
    targets = {}
    for path in paths:
        relative = path.relative_to(source_root)
        if existing_root:
            relative = path.relative_to(existing_root)
        else:
            for index, part in enumerate(relative.parts[:-1]):
                if part.casefold() == 'meshes':
                    relative = Path(*relative.parts[index + 1:])
                    break
        targets[path] = prefix / relative
    # Fallout resolves asset names without case sensitivity, even if planning on POSIX.
    counts = Counter(PureWindowsPath(target) for target in targets.values())
    return {path: (target, counts[PureWindowsPath(target)] > 1) for path, target in targets.items()}


def default_mesh_report(output_root):
    name = 'mesh_' + time.strftime('%Y%m%d-%H%M%S') + '_' + uuid.uuid4().hex + '.json'
    return output_root / 'reports' / name


def _is_reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & _REPARSE_POINT)


def _within(path, root):
    return path == root or path.is_relative_to(root)


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes
    import msvcrt

    class _AttributeTagInfo(ctypes.Structure):
        _fields_ = [('attributes', wintypes.DWORD), ('tag', wintypes.DWORD)]

    _kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    _create = _kernel.CreateFileW
    _create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _create.restype = wintypes.HANDLE
    _inspect = _kernel.GetFileInformationByHandleEx
    _inspect.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    _close = _kernel.CloseHandle
    _close.argtypes = [wintypes.HANDLE]

    def _entry_handle(path, directory):
        # OPEN_EXISTING | OPEN_REPARSE_POINT: inspect the entry that was opened.
        # Directory handles deny share-delete. Input file handles also deny writes.
        handle = _create(str(path), 0x80 if directory else 0x80000000,
                         3 if directory else 1, None, 3, 0x02200000, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            info = _AttributeTagInfo()
            if not _inspect(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise ctypes.WinError(ctypes.get_last_error())
            if info.attributes & _REPARSE_POINT or bool(info.attributes & 0x10) != directory:
                raise ValueError('Unexpected file type or reparse point: ' + str(path))
        except BaseException:
            _close(handle)
            raise
        return handle


def _hold_directory(part, stack):
    if os.name == 'nt':
        stack.callback(_close, _entry_handle(part, True))
    else:
        info = part.lstat()
        if _is_reparse(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Expected an ordinary directory: ' + str(part))


@contextmanager
def _directory_chain(directory, before_create=None):
    """Walk root to leaf, retaining every Windows parent until the operation ends."""
    with ExitStack() as stack:
        for part in (*reversed(directory.parents), directory):
            try:
                _hold_directory(part, stack)
            except FileNotFoundError:
                if before_create is None:
                    raise
                before_create(part.parent, required=True)
                try:
                    part.mkdir()
                except FileExistsError:
                    pass
                _hold_directory(part, stack)
        yield


@contextmanager
def open_nif_source(value):
    path = absolute_path(value)
    with _directory_chain(path.parent):
        if os.name == 'nt':
            handle = _entry_handle(path, False)
            try:
                descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            except BaseException:
                _close(handle)
                raise
        else:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            yield stream


class OutputBoundary:
    """Fail closed on escaped paths, reparse ancestors and observed replacements."""

    def __init__(self, output_root, source_root):
        self.output_root = absolute_path(output_root)
        self.source_root = absolute_path(source_root)
        self._directories = {}
        self._check_directory(self.source_root, required=True)
        self._check_directory(self.output_root)
        self._source_canonical = self.source_root.resolve(strict=True)
        self._output_canonical = self.output_root.resolve(strict=False)
        if (_within(self._output_canonical, self._source_canonical)
                or _within(self._source_canonical, self._output_canonical)):
            raise ValueError('Source and approved output directories must be separate')

    def _check_directory(self, directory, required=False):
        """lstat each existing ancestor; remember identities for this operation."""
        for path in (*reversed(directory.parents), directory):
            try:
                info = path.lstat()
            except FileNotFoundError:
                if required or path in self._directories:
                    raise ValueError('Approved directory disappeared: ' + str(path))
                return
            if _is_reparse(info):
                raise ValueError('Symlink/junction/reparse directories are not allowed: ' + str(path))
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError('Path ancestor is not a directory: ' + str(path))
            identity = (info.st_dev, info.st_ino)
            previous = self._directories.setdefault(path, identity)
            if previous != identity:
                raise ValueError('Approved directory was replaced: ' + str(path))

    def _roots(self):
        self._check_directory(self.source_root, required=True)
        self._check_directory(self.output_root)
        if (self.source_root.resolve(strict=True) != self._source_canonical
                or self.output_root.resolve(strict=False) != self._output_canonical):
            raise ValueError('Approved directory resolution changed')

    def validate(self, value, must_be_absent=False):
        path = absolute_path(value)
        if path == self.output_root or not path.is_relative_to(self.output_root):
            raise ValueError('Output is outside the approved directory: ' + str(path))
        self._roots()
        self._check_directory(path.parent)
        resolved = path.resolve(strict=False)
        if (not resolved.is_relative_to(self._output_canonical)
                or _within(resolved, self._source_canonical)):
            raise ValueError('Output escaped its approved boundary: ' + str(path))
        try:
            info = path.lstat()
        except FileNotFoundError:
            return path
        if _is_reparse(info):
            raise ValueError('Reparse output files are not allowed: ' + str(path))
        if must_be_absent:
            raise FileExistsError('Output already exists; original preserved: ' + str(path))
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Output is not a regular file: ' + str(path))
        return path

    def validate_source(self, value):
        source = absolute_path(value)
        self._roots()
        if not source.is_relative_to(self.source_root):
            raise ValueError('Source file is outside the approved source directory')
        self._check_directory(source.parent, required=True)
        info = source.lstat()
        if _is_reparse(info) or not stat.S_ISREG(info.st_mode):
            raise ValueError('Source must be a regular non-reparse file')
        if not source.resolve(strict=True).is_relative_to(self._source_canonical):
            raise ValueError('Source resolution escaped its approved directory')
        return source

    @contextmanager
    def writing(self, value):
        path = self.validate(value, must_be_absent=True)
        with _directory_chain(path.parent, self._check_directory):
            yield self.validate(path, must_be_absent=True)

    def prepare_parent(self, value):
        with self.writing(value) as path:
            return path

    def write_report(self, target, data):
        """Expose the report name only after successful serialization and close."""
        with self.writing(target) as target:
            staged = target.with_name('.mesh-converter-' + uuid.uuid4().hex + '.tmp')
            created = False
            try:
                with staged.open('x', encoding='utf-8') as stream:
                    created = True
                    json.dump(data, stream, ensure_ascii=True, indent=2)
                return self.publish(staged, target)
            finally:
                if created:
                    self.cleanup(staged)

    def publish(self, staged, target):
        """Same-directory atomic publication, never replace an existing target."""
        staged = self.validate(staged)
        target = self.validate(target, must_be_absent=True)
        if staged.parent != target.parent or staged == target:
            raise ValueError('Staged output must be a distinct file beside its target')
        info = staged.lstat()
        if not stat.S_ISREG(info.st_mode) or _is_reparse(info) or info.st_nlink != 1:
            raise ValueError('Staged output must be a regular file with one link')
        with _directory_chain(target.parent):
            self.validate(staged)
            self.validate(target, must_be_absent=True)
            if os.name == 'nt':
                os.rename(staged, target)  # Windows refuses an existing destination.
            else:
                os.link(staged, target)  # POSIX rename would overwrite.
                self.cleanup(staged)
            self.validate(target)
        return target

    def cleanup(self, staged):
        """Never follow a changed boundary to delete a leftover staging file."""
        if staged is None:
            return False
        try:
            staged = self.validate(staged)
            if not (staged.name.startswith(('.mesh-converter-', '.nifshift-'))
                    and staged.suffix == '.tmp'):
                return False
            info = staged.lstat()
            if not stat.S_ISREG(info.st_mode) or _is_reparse(info):
                return False
            with _directory_chain(staged.parent):
                self.validate(staged)
                staged.unlink()
            return True
        except (OSError, ValueError):
            # If a directory changed, leave the file for manual inspection.
            return False
