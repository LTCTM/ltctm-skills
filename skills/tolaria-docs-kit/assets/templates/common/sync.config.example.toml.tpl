# 源码同步与远端构建配置模板（sync_build.py 使用）。
# 复制本文件为 sync.config.toml 后填写；sync.config.toml 已在 .gitignore 中排除。
# 本文件用于把「源码」（.gitignore 未排除的全部文件）同步到服务器，由服务器执行 uv / just 构建；
# 静态产物部署使用 deploy.config.example.toml 与 deploy_hugo.py。
# --mode archive 打包压缩包（默认 tar.gz）可以不依赖本文件生成与 FreeFileSync 兼容的同步包。

# SSH 登录用户名（仅 --mode ssh 需要；--mode archive 打包不需要）。
ssh_user = ""

# 存放服务器地址（主机名或 IP）的环境变量名；注意填变量「名」，不是地址本身。
host_env = ""

# 远端持久构建目录：$HOME/<remote_base>/<remote_name>。
# 同步不会清空该目录：.venv/、.web/bin/、.web/themes/、.git/ 以及受保护配置都会保留。
remote_base = "builds"
remote_name = "{{PROJECT_NAME}}"

# 同步完成后在远端（或 FreeFileSync 同步成功后）执行的构建命令。
# 覆盖 server 构建用 --cmd；--no-build 只同步不构建；--mode archive 时它写入 FreeFileSync 的 PostSyncCommand。
build_command = "uv run --project .scripts just build"

# 同步模式（与 FreeFileSync 的 <Synchronize> 一致）：
# update（默认，只新增/覆盖、不删目标文件）、mirror（镜像：删除目标端多余且未忽略/未受保护的文件，例如目标端遗留的旧脚本 b.py）、two-way（双向合并，需要 sync.ffs_db）。
sync_variant = "update"

# 对比模式：content（默认，按文件内容，源码同步最稳妥）、time-size、size。
compare = "content"

# 删除策略（--mode archive 默认 recycle-bin，--mode ssh 默认 permanent）：
# recycle-bin（移入回收站）、permanent（直接删除）、versioning（移入版本备份目录，需同时填 versioning_folder）。
deletion_policy = "recycle-bin"
# versioning_folder = ".sync-backup"

# --mode archive 的输出路径（默认 <repo-root>/<project>-sync.tar.gz；相对路径按仓库根解析；CLI --out 可覆盖）。
# 后缀为 .zip 时自动生成 zip；其他后缀默认 tar.gz。
# out = "dist/{{PROJECT_NAME}}-sync.zip"

# 可选：仅对本机生效的额外排除 / 保护规则（gitignore 语法；团队共享规则写进 .syncignore / .syncprotect）。
# protect 只建议写正向保护路径：FreeFileSync 全局 <Exclude> 无法表达 ! 反选，! 规则会进入 JSON warnings 并被忽略。
# exclude = ["tests/fixtures/large-data/**"]
# protect = ["app/sensitive_api_config.json"]
