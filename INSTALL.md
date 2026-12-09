# 安装说明

这是“采风”的安装说明：仓库里有 **17 个中文写作风格引擎**，每个引擎都是一个给 AI agent 用的 skill，把 `engines/<name>-writing/` 放进宿主的 skills 目录，宿主就能在合适的任务里调用它。

> 一句话：把作家的笔法拆成可执行的规则，装进你的 AI。

## 关于 API key、隐私与文件类型

- **不需要 API key**：这些引擎不调用任何外部接口，不需要为它们配置密钥；你仍然需要能正常使用宿主本身（例如已登录的 Claude Code）。
- **不上传任何文本**：安装器只在本机复制或链接文件，不联网；引擎的规则文件也没有联网逻辑。你在宿主里输入的文本是否会被上传，取决于宿主和模型服务的条款，与本仓库无关。
- **规则是纯 Markdown**：引擎的规则本体是 `SKILL.md` 和 `references/` 里的 Markdown 文本，没有需要安装的依赖。`examples/` 里是示例（多数是 `.md`，个别是 `.html`），每个引擎目录还带有 `test-prompts.json` 测试样例；`gongwen-writing` 另有一个可选的本地脚本 `scripts/to_docx.py`，它依赖 `python-docx`，只有你主动运行它时才会用到，与安装器无关。安装器只复制这些文件，不会执行任何脚本。

## 环境要求

- 一个支持 skills 机制的 agent 宿主。Claude Code 读取 `~/.claude/skills`；DSH / 通用 agents 约定读取 `~/.agents/skills`。其它宿主是否读取这些目录，待验证。
- 用一键脚本时需要 Python 3；脚本只用标准库，不需要 `pip install`。
- 手动拷贝不需要 Python。

## 三种安装方式

### 方式一：一键脚本（推荐）

在仓库根目录执行：

```bash
python tools/install_skills.py --target both
```

`--target` 的取值：

| 取值 | 安装到 |
|---|---|
| `agents` | `~/.agents/skills`（DSH / 通用 agents 约定） |
| `claude` | `~/.claude/skills`（Claude Code 约定） |
| `both` | 两个都装；不传 `--target` 时默认也是 `both` |

Windows 下 `~` 指 `C:\Users\<你的用户名>`。目标目录不存在时，脚本会自动创建。

建议先演练，确认要装哪些、装到哪里，不会写任何文件：

```bash
python tools/install_skills.py --target both --dry-run
```

查看仓库里可安装的引擎和它们的 description：

```bash
python tools/install_skills.py --list
```

默认**不会**覆盖已有同名目录，而是跳过并在汇总里说明。确认要覆盖时再加 `--force`。

### 方式二：手动拷贝

1. 找到或创建 skills 目录：
   - Claude Code：`C:\Users\<你的用户名>\.claude\skills\`（macOS / Linux：`~/.claude/skills/`）
   - DSH / 通用 agents：`C:\Users\<你的用户名>\.agents\skills\`（macOS / Linux：`~/.agents/skills/`）

2. 在仓库根目录，把**整个引擎目录**拷进去，目录名保持 `<name>-writing`，不要只拷 `SKILL.md`。如果目标目录已经存在，先备份或移走旧目录，避免新旧文件混在一起。

   Windows PowerShell（以 `sanlian-writing` 为例）：

   ```powershell
   $dest = "$env:USERPROFILE\.agents\skills\sanlian-writing"
   New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills" | Out-Null
   New-Item -ItemType Directory -Force $dest | Out-Null
   Copy-Item -Recurse -Force ".\engines\sanlian-writing\*" $dest
   ```

   macOS / Linux：

   ```bash
   mkdir -p ~/.agents/skills
   cp -R engines/sanlian-writing ~/.agents/skills/
   ```

   要装到 Claude Code，把上面的 `.agents` 换成 `.claude` 即可。

3. 拷贝完成后确认结构（以 `sanlian-writing` 为例，具体文件因引擎而异）：

   ```text
   ~/.agents/skills/sanlian-writing/
     SKILL.md
     references/
     examples/
     test-prompts.json
   ```

   有的引擎还带 `assets/` 或 `scripts/`，一并拷贝即可。

### 方式三：只装一个

用脚本，只装 `sanlian-writing`：

```bash
python tools/install_skills.py --target agents --only sanlian-writing
```

`--only` 可以重复传，装多个但不必全装：

```bash
python tools/install_skills.py --target both --only sanlian-writing --only gongwen-writing
```

也可以只手动拷贝 `engines/sanlian-writing/` 这一个目录，方法同上。

## 装完之后怎么用

在支持 skills 的宿主里，直接用自然语言说明任务即可。宿主会根据 `SKILL.md` 里的 `description` 判断是否调用对应引擎。

**例 1：写城市观察文**

> 用 sanlian-writing 写一篇城市观察文，主题是“年轻人为什么开始在早餐店坐两小时”。

**例 2：写公文请示**

> 用 gongwen-writing 帮我写个请示：向市财政局申请增加年度办公经费 20 万元，语气正式。

如果宿主没有自动识别，可以在提问里直接点名引擎，例如“用 sanlian-writing 写……”。不同宿主、不同版本的自动触发行为可能不同，这一点待验证。

## 常见问题

### 装完没反应怎么办

1. **重启宿主**。有些宿主只在启动时扫描 skills 目录，重启后再试（具体行为因宿主而异）。
2. **检查 skills 目录**：确认文件真的在这里：
   - `~/.claude/skills/sanlian-writing/SKILL.md`
   - `~/.agents/skills/sanlian-writing/SKILL.md`
3. 确认 `SKILL.md` 直接位于引擎目录根部，`references/`、`examples/` 等子目录也一起拷进来了。
4. 确认你的宿主读取的是哪个目录。`~/.agents/skills` 是 DSH / 通用 agents 的约定；其它宿主是否读取它，待验证。
5. 在对话里直接点名引擎，例如“用 sanlian-writing 写……”。

### 已有同名 skill 怎么办

默认跳过，不会覆盖。运行汇总里会显示“目标已存在”和跳过原因。

确认要覆盖时加 `--force`：

```bash
python tools/install_skills.py --target claude --only sanlian-writing --force
```

`--force` 会先删除目标位置的同名目录，再写入仓库里的版本。如果你改过旧目录里的内容，先备份。手动拷贝时同理：先移走或备份旧目录。

### Windows 下用 `--link` 失败怎么办

没有创建符号链接的权限时，脚本会自动回退为复制，并打印提示，功能不受影响。

符号链接指向仓库里的源目录，移动仓库后链接会失效；复制则不受影响，但仓库更新后需要重新运行安装器。

### 怎么卸载

如果是默认复制安装，删除对应目录即可。Windows PowerShell：

```powershell
Remove-Item -Recurse "$env:USERPROFILE\.agents\skills\sanlian-writing"
```

macOS / Linux：

```bash
rm -rf ~/.agents/skills/sanlian-writing
```

如果是用 `--link` 安装的，删除的是链接本身，不要删到仓库里的源目录。Windows 上可以用 `cmd /c rmdir <链接路径>` 删除目录链接。

## 许可

MIT，见仓库根目录的 `LICENSE`。
