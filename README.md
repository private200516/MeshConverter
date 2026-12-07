# Mesh Converter 1.1

## 1.1 · 批量转换 / Batch conversion

选择 NIF 或模型文件夹、选好 Mod 导出根目录，点击「开始转换」。预检可单独运行。运行时可查看当前页的进度和滚动日志，程序会保留已完成的模型，并跳过已有的目标文件。

Select a NIF or a mesh folder, choose a mod export root, then start. Preflight is optional. Completed files are kept on cancellation. Existing output files are skipped.

已支持一部分点光源和聚光源及其亮度、半径、颜色动画的双向转换。静态网格写出也减少了逐顶点处理。HITLOBBY 两扇小门的可见模型与开关动画可通过「仅模型」导出。其独立门叶碰撞仍需单独处理。

<p><img src="assets/toolkit-logo.png" width="96" alt="76 Converter Toolkit logo"></p>

> 单个 NIF 或嵌套目录均按原 meshes 路径导出。设置可关闭转换报告，实时日志继续显示。
>
> Select the shared mod root to preserve the original meshes path, even for a single NIF. Conversion reports are optional and live progress stays available. [测试记录 / Validation](SECURITY_VALIDATION.json)



> **基础安全修订 / Included security revision:** `security-hardening-20261117` · ALPHA 1.0。399 项回归通过；见 [安全更新](SECURITY_REVISION_20261117.md)、[安全边界](SECURITY.md) 和 [构建记录](BUILD_PROVENANCE.json)。

> **历史动效验证 / Historical motion validation:** 2026-11-17 Pinterest motion. 启动 1400ms、关闭 650ms；323 项回归通过。详见 [MOTION_REVISION_20261117.md](MOTION_REVISION_20261117.md)。

> 历史记录：较早的 runtime-motion 更新共通过 315 项测试，保留在 [VALIDATION_20261117.md](VALIDATION_20261117.md) 供追溯；该动效阶段采用上方的 323 项验证；当前安全修订结果以上方链接为准。下文“本次整理／未运行”等陈述属于 10 月源码发布阶段的历史说明。

在本地转换受支持的 Fallout 76 BS155 ↔ Fallout 4 BS130 NIF 结构。项目代码采用 GPL-3.0；作者为 Private0516。原项目使用 GPT-6 Astra 辅助开发，代码与界面包含 AI 生成内容。本项目不代表 Bethesda、OpenAI 或依赖项目背书。

这是完整的源代码开发包，包含原包的 `ui.html`、字体、图标及救护车线框界面资源；这些资源的公开发布已获用户明确授权；字体与线框资源保留经核对的原始字节，图标更新为本轮作者提供的 Toolkit Logo，`ui.html` 已纳入本轮动效更新。包内没有预编译产品 EXE、Python runtime 或安装后的 vendor 依赖，也不提供用于转换的游戏样本或游戏资源库。第三方组件仍适用各自许可。

## Windows 下载

[Windows 下载 / Release 1.1](https://github.com/private200516/MeshConverter/releases/tag/v1.1) · [SHA256 校验文件](https://github.com/private200516/MeshConverter/releases/download/v1.1/SHA256SUMS.txt)

下载后先核对 ZIP 的 SHA256，再完整解压，并保留包内配套目录。Windows 分发包与源码开发包分别审核，文件布局以下载包内说明为准；下文的源码环境说明不描述 ZIP 内的组件。

ZIP 使用上面的独立校验文件。`SOURCE_MANIFEST.json` 仅记录源码文件身份，不是下载 ZIP 的校验清单。源码准备流程不生成 Windows ZIP，也不据这些链接声称已经重新构建产品、验证重新打包结果，或确认其与历史 B6 ZIP 逐字相同。下载包的内容与打包校验由独立分发审核负责。

## 安装源码依赖

在仓库根目录使用 Windows x64 与 Python 3.12，创建独立环境。以下是供开发者自行执行的命令；本次文档整理没有执行安装、产品或测试。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

依赖版本由 `requirements-runtime.txt` 固定。继续前，必须按 [UPSTREAM_DEPENDENCIES.md](UPSTREAM_DEPENDENCIES.md) 校验并部署 `vendor_patch/manifest.json` 指定的两个 pywebview 补丁文件；不能只安装上游包后把它当作本项目已审查的 GUI 依赖。补丁仅部署到这个独立 venv，保留上游 BSD 版权、许可和 `.dist-info` 元数据。

本仓库以源码根目录为工作目录，开发时不需要 `app/`、`runtime/`、`vendor/` 的发布包布局。Windows GUI 还需要 .NET Framework 和已安装的 Microsoft Edge WebView2 Runtime；本包不自动安装或修改这些系统组件。

## GUI 源码启动

完成固定依赖安装和两个 pywebview 补丁的核验部署后，在仓库根目录启动：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 .\app.py
```

选择 NIF 文件或目录，指定与 Texture Converter 共用的 Mod 根目录，点击「开始转换」。如需先查看哪些模型受支持，可点击「仅预检」。例如单独选择 `FO76/meshes/setdressing/shovel01.nif` 并导出到 `MyMod`，会得到 `MyMod/meshes/setdressing/shovel01.nif`。打散存放、没有 `meshes` 上级目录的文件，采用所选输入目录内的相对路径。带蒙皮的输入可选择相应的目标骨架。

## CLI

输入和输出必须分离。下列相对目录由使用者自行准备，仓库不提供游戏文件。先备份自己的资产，输出使用新目录；不要把游戏资源或运行结果提交到仓库。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 .\batch_nif.py '..\assets-owned\mesh76' '..\results\mesh-preflight' --direction 76-to-4 --no-collision --preflight
.\.venv\Scripts\python.exe -B -X utf8 .\batch_nif.py '..\assets-owned\mesh76' '..\results\mesh-76-to-4' --direction 76-to-4 --no-collision
.\.venv\Scripts\python.exe -B -X utf8 .\batch_nif.py '..\assets-owned\mesh4' '..\results\mesh-4-to-76' --direction 4-to-76 --no-collision
```

默认保存转换报告到所选根目录下的 `reports/mesh_*.json`。可在界面关闭报告，或在命令行传入 `--no-report`。与 `--preflight` 同用时只在终端显示检查结果。`--no-collision` 明确关闭碰撞输出，不能据此声称物理效果保留。带蒙皮的输入还需要匹配目标游戏、角色家族及第一/第三人称变体的骨架参考，可用 `--reference` 指定目标 Meshes 目录或 `skeleton.nif`。

检查每个文件的 `passed`、`rejected`、`skipped` 和具体原因。已有目标文件会跳过；支持的二进制结构通过校验，不等于已在游戏内验证。此工具不转换 BGSM、BGEM 或 DDS，也不提供通用骨骼重定向、完整 Havok 物理迁移或任意 NIF 支持。

## 已有验证与当前边界

既有 B6 工程记录中，Mesh 与 Texture 两个工具合计有 **166 项自动化合成检查：原批次 164 项，加独立夹具修正后的 2 项补充检查**；不是每个仓库各 166 项。两项补充针对 Mesh 调度测试，使用单独的修正夹具。原 T8 聚合报告仍保留失败状态，不改写成全通过。

准备包已按批准纳入 `tests/test_scheduling.py` 的夹具修正，原产品代码不因此改变。166 仍是上述历史检查记录的合计，不是本次准备包的新测试结果。本次未运行当前仓库的测试，不能承诺 `unittest discover` 全绿或得到 166 项。开发者可在完成依赖和补丁校验后自行检查：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

既有合成 CLI 记录覆盖 Mesh 两个转换方向，以及 Texture 两个方向的材质单独转换。这些历史记录不等于本次源码包重新测试通过。真实资产普适兼容性、游戏内效果、GUI 取消延迟、完整动态安全与杀毒软件放行均未由此确认。

## 构建、隐私与许可

`tools/legacy/` 中的旧构建器仅保留为本地工程参考，依赖原开发环境，不是新的通用公开构建流程。本包没有新生成或认证任何发布二进制。

正常 GUI 会在当前用户本地应用数据目录保存偏好、WebView2 数据和启动日志；CLI 报告也可能包含输入路径、文件名和哈希。分享报告前检查这些本地信息。此处不附原始审计报告、机器标识或私人路径。

项目代码见 [LICENSE](LICENSE)。PyNifly 的 Havok 代码及 pywebview 补丁保留各自原始版权和许可，见 [THIRD_PARTY.md](THIRD_PARTY.md)、`vendor_patch/LICENSE.pywebview.txt` 与 [UPSTREAM_DEPENDENCIES.md](UPSTREAM_DEPENDENCIES.md)。资源随包发布的范围已获用户确认；项目 GPL 不重新许可第三方字体、图标、依赖或其他人的游戏资产，也不构成对所有第三方许可的统一认证。

English: Complete source-development package with the original authorized UI HTML, fonts, icon and ambulance wireframe. Install pinned dependencies, verify/apply the two local pywebview overlays in an isolated venv, then run `python app.py` on Windows with .NET Framework and WebView2. Product EXEs and packaged runtimes are not included. Historical combined checks are not a fresh pass of this repository; game, security, cancellation-latency and release acceptance remain unverified.

## 完整动画设置更新 / Full-motion update — 2026-11-17

Mesh 已移除“减少动态效果”设置，清除旧的该项偏好，并完整播放程序动画。系统减少动画偏好不再锁定本程序的动画；后台、失焦及关闭预览旋转时的暂停机制保留。

The reduced-motion option has been removed from Mesh Converter. The old preference is cleared and full application animations remain enabled even when the operating system requests reduced motion. Background rendering pauses and the separate model-rotation setting continue to work.
