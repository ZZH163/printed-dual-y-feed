# 印刷正交双 Y 馈线 · Codex Skill

用于在已有贴片、基板和地平面的 HFSS 工程上装配和检查印刷正交双 Y 馈线。仓库包含技能说明、工程接入流程、AEDT IronPython 模块和验证示例。

## 安装

在 Codex 中发送下面这句话。Codex 的 `skill-installer` 会安装完整仓库，从而保留 `SKILL.md` 与配套脚本的相对路径。

```text
用 $skill-installer 从 GitHub 安装 ZZH163/printed-dual-y-feed。分支 main，技能路径 .，安装名称 printed-dual-y-feed。
```

安装后打开一个新 Codex 会话，输入 `$printed-dual-y-feed`。

### 手动安装（Windows PowerShell）

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skillPath = Join-Path $codexDir 'skills/printed-dual-y-feed'
git clone https://github.com/ZZH163/printed-dual-y-feed.git $skillPath
```

也可以[下载 ZIP](https://github.com/ZZH163/printed-dual-y-feed/archive/refs/heads/main.zip)，把解压的目录改名为 `printed-dual-y-feed`，放入 Codex 的 `skills` 目录。安装后的目录应直接包含 `SKILL.md` 和配套脚本。

用 Git 安装后可在 PowerShell 中运行 `git -C $skillPath pull --ff-only` 更新。用 Codex 安装器或 ZIP 安装后，可先备份旧目录，再安装新版。

## 使用

在 Codex 中说明目标工程、已知铜层和馈点，并明确是否需要启动求解。例如：

> $printed-dual-y-feed 在这个 HFSS 工程的副本中装配正交双 Y 馈线。按现有贴片和叠层确定馈点与跨层避让，配置分析设置与扫频，做几何回读和 Validation Check，先不启动求解。

安装技能只需 Codex。执行配套验证脚本需要 Windows 上的 AEDT 2024 R1 和 [HFSS MCP 连接器](https://github.com/ZZH163/hfss-connector)。脚本使用 AEDT 的 IronPython 环境。工程接入和验证步骤见 [setup-workflow.md](setup-workflow.md)。

[MIT 许可证](LICENSE)
