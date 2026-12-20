# 部署配置模板。
# 复制本文件为 deploy.config.toml 后逐项填写；deploy.config.toml 已在
# .gitignore 中排除，不会被提交。任何一项留空，部署脚本都会报错退出。

# SSH 登录用户名。部署时执行的命令等价于：
#   ssh <ssh_user>@<服务器地址>
ssh_user = ""

# 存放服务器地址（主机名或 IP）的环境变量名。
# 注意这里填的是变量「名」而不是地址本身；例如填 "MY_SERVER"，
# 脚本运行时就从环境变量 MY_SERVER 读取地址。
host_env = ""

# 服务器上的目标目录，相对登录用户的 home 目录，不要以 / 开头。
# 脚本会在这个目录下创建或替换站点文件夹。
# 例如 "sites" 对应服务器上的 $HOME/sites。
remote_base = ""

# 站点文件夹名。部署时压缩包先解到同级临时目录，再原子切换为该名字的目录：
#   $HOME/<remote_base>/<remote_name>
remote_name = "{{PROJECT_NAME}}"
