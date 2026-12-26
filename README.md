# Ordo

开箱即用的 Agentic Git Flow 仓库模板。基于 GitHub Issues、Matt Pocock 工程技能（`mattpocock-skills`）与 pstack 组织协作，内置 Git Flow + Conventional Commits 分支/提交规范、确定性 Python OOP 检查、两阶段 AI 代码审查，以及首次启动即自动补齐分支、rulesets、triage 标签、Actions secrets 与 Claude 插件的自举机制。

## 内容

| 路径 | 作用 |
| --- | --- |
| `AGENTS.md` | 唯一仓库入口（不另建 `CLAUDE.md`，Claude Code 原生读取 `AGENTS.md`），避免 `setup-matt-pocock-skills` 把 `## Agent skills` 写进两个文件 |
| `docs/agents/` | `issue-tracker.md`、`triage-labels.md`、`domain.md` 与 `setup-matt-pocock-skills` 种子一致；另有 `git-flow.md`、`auto-mode.md` |
| `.claude/settings.json` | 声明 `mattpocock` / `cursor-plugins` 插件市场，启用 `mattpocock-skills` 与 `pstack`，注册 `SessionStart` 自举与 review autofix hook |
| `.claude/rules/pstack-models.md` | 项目级 pstack 模型规则（Claude Code 自动加载，格式同 `setup-pstack`） |
| `.claude/hooks/` | `bootstrap.sh`（首次启动幂等自举）与 `review-autofix-*.sh`（监听 PR 的 AI 审查结果、返回给会话并在停止前提醒未处理项） |
| `GLOSSARY.md` | 领域术语文档（符合 `domain-modeling` 的 `GLOSSARY-FORMAT.md`）；ADR 按需懒创建于 `docs/adr/0001-<slug>.md` |
| `gitflow.toml` | Git Flow 与 Conventional Commits 规则的唯一来源 |
| `python-rules.toml` | Python OOP/组合规则的确定性检查配置（属性上限、允许的第三方基类等）及覆盖范围注释 |
| `auto-mode.toml` | `~/.claude/rules/` 中未被确定性检查覆盖、且无法确定性化的判断性规则的 auto mode soft deny 源文件（由自举合并进 `~/.claude/settings.json`，见 `docs/agents/auto-mode.md`） |
| `Makefile` | 任务运行器：`make help` 列出全部任务（hooks、lint、test、bootstrap、issue 分支生命周期、AI 审查）；目标只调用 `.github/` 与 `.githooks/lib/` 中的代码 |
| `.githooks/` | `lib/lint_git.py`（分支/提交/PR 校验）、`lib/lint_python.py`（Python OOP 规则的 AST 确定性检查）与 `pre-commit`、`commit-msg`、`pre-push` 钩子（只调用 `make` 目标） |
| `.github/` | `bootstrap_repo.py`、`branch_lifecycle.py`、`ai_review.py`、`review_autofix.py` 与 `review/`：仓库自举（含派生新仓库的模板专用文件清理）、短期分支回收、AI 审查范围与发布、review autofix 监听逻辑（无 `scripts/` 目录） |
| `REVIEW.md` | PR-Agent 和 Claude Code 共用的审查策略 |
| `.github/workflows/` | `git-flow lint`、`issue branch lifecycle` 与 `AI review` |
| `.github/rulesets/` | GitHub 分支 ruleset 定义（保护 `main`/`develop`、限制分支创建名） |

## 使用

1. 在 GitHub 上用 **Use this template** 创建新仓库（或 `gh repo create <name> --template <owner>/<本模板仓库>`），clone 到本地。
2. 在本机准备好前置条件：
   - `gh auth login`（有目标仓库 admin 权限）；
   - 提供 AI 审查用的 API key（GitHub 不会把模板仓库的 secret 复制给新仓库）：

     ```sh
     echo 'ANTHROPIC_API_KEY=<你的 BigModel key>' > .env
     ```

     `.env` 已在 `.gitignore` 中，不会被提交。也可以在 shell 中 `export ANTHROPIC_API_KEY=...`；若当前 `gh` 登录 token 权限不足（rulesets、标签或 Actions secrets），可在 `.env` 中另配 `GH_ADMIN_TOKEN`（同时需要 Administration、Secrets、Issues 的读写权限）。
   - 若新仓库为**私有**且个人账号是 **GitHub Free**，GitHub 不会启用私有仓库的 rulesets（需 GitHub Pro 或把仓库设为公开）。
3. 在仓库目录启动 Claude Code 并接受工作区信任提示：
   - 首次 `SessionStart` 会自动通过 `make bootstrap-auto` 运行仓库自举（`.github/bootstrap_repo.py --auto`），完成本地 hooks、`develop` 分支、关闭“合并后自动删分支”（交给 issue 生命周期）、triage 标签、rulesets、`ANTHROPIC_API_KEY` secret、auto mode soft deny 同步，以及 `mattpocock-skills`、`pstack` 插件安装。
   - 由模板创建的新仓库还会在首次自举时删除与仓库内模板清单（`.github/template_manifest.json`，记录模板专用文件的路径与 SHA-256）完全一致且无额外文件的模板专用 `tests/` 与 `.env.example`（用户改动或新增文件、浅克隆（shallow）或提交内容与清单不一致时保留并告警，模板仓库自身跳过）；清单由 `make template-manifest` 在模板仓库中重新生成（非模板仓库会拒绝并告警、清单保持不变），清单同步检查仅在模板仓库中运行；无 `tests/` 时 `make test` 输出提示并跳过。
   - 若插件是在本次会话中途安装的，执行 `/reload-plugins` 或重开会话即可加载 `/mattpocock-skills:*` 与 `/pstack:*`。
   - 不启动 Claude Code 时，也可直接运行 `make bootstrap`。

  新仓库随模板继承根目录 `Makefile` 与 `.github/`、`.githooks/lib/` 任务脚本：所有任务通过 `make` 运行（`make help`），不再使用 `scripts/` 目录。

之后可在新仓库里直接运行 `/mattpocock-skills:setup-matt-pocock-skills` 和 `/pstack:setup-pstack` 复核/定制配置：模板预置的文件与这两个技能的标准输出一致。

## AI 检查

配置仓库 Actions secret `ANTHROPIC_API_KEY` 后，PR-Agent 先快审并更新 PR 描述，快审没有阻塞问题时再由 Claude Code Action 深审。两者共用一条持续更新的 PR 评论。前两轮审查完整 PR，第三轮起只审增量。第三轮或之后仍有阻塞问题时，工作流会暂停并请作者重新考虑方案。调整后，作者或维护者可评论 `/review restart` 重新开始。

会话中创建 PR 时，review autofix hooks 会专门监听该 PR，阻塞等待 AI 审查结果并返回给会话，由 hook 消息直接给出处理规则；状态持久化，Claude Code 重启后自动恢复。详见 [Review autofix](docs/agents/git-flow.md#review-autofix)。

## 校验规则

- 分支：`main`、`develop`（受保护）、`feature/<kebab-case>`、`release/<x.y.z>`、`hotfix/<x.y.z>`、`support/<major>.x`。
- 提交：Conventional Commits `<type>(<scope>): <summary>`。
- PR：head → base 符合 Git Flow，描述必须链接至少一个 issue（如 `Closes #12`）；`release/*`、`hotfix/*` squash 合入 `main` 后通过 `main` → `develop` 的 merge commit 同步 PR 回合。
- 短期分支删除：`feature/*`、`release/*`、`hotfix/*` 禁止手动删除（本地 `pre-push` 拦截，合并 PR 不加 `--delete-branch`；网页/API 误删且关联 issue 未关闭时由看门狗自动恢复），统一由 `issue-branch-lifecycle.yml` 在关联 issue 全部关闭且分支无 open PR 后自动删除；issue 本身只关闭不物理删除。详见 `docs/agents/git-flow.md`。

## Python 提交前确定性检查

`.githooks/lib/lint_python.py` 用纯 `ast` 对 Python OOP/组合规则做确定性检查（零第三方依赖），在 `pre-commit`（检查 git 暂存区中的 `.py` 文件）和 CI（检查全部 `.py` 文件并跑 `tests/test_lint_python.py`）强制执行：

- 禁止模块级自由函数（`main` 除外）及模块级赋值 lambda（`PY101`）。
- 禁止继承具体实现类；只允许 `Protocol`/`ABC` 接口（含跨文件定义的接口）、异常类、`NamedTuple`/`TypedDict`/`Enum` 及 `python-rules.toml` 里 `allowed_bases` 配置的框架基类（`PY201`）。
- 普通类最多 10 个实例属性（`dataclass` 等纯数据类豁免），禁止用 `self.context/state/data/options` 存非结构化 `dict` 绕过（`PY301`/`PY302`）。
- 禁止 `Helper`/`Utils`/`Common` 等泛化类名、下划线开头的私有类名、嵌套/函数内类、纯静态方法工具类（`PY401`–`PY403`）。
- 禁止目录/包名含下划线（`PY501`）；禁止相对 import、`try` 块内 import、函数或类体内 import（`PY601`–`PY603`）。

哪些属于确定性覆盖、哪些仍需人工评审（如“职责是否单一”“调用方是否依赖接口类型”），已在 `python-rules.toml` 头部注释中逐条写明。手动运行：`make lint-python` 或 `make lint-python-staged`。

无法确定性化的判断性规则由 auto mode soft deny 在工具调用时软约束，见 `docs/agents/auto-mode.md`。
