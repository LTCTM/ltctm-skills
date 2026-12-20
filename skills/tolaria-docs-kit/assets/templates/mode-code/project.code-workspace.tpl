{
    "folders": [
        {
            "name": "{{PROJECT_TITLE}}",
            "path": "."
        },
        {
            "name": "应用代码 (app)",
            "path": "app"
        },
        {
            "name": "文档库 (docs-vault)",
            "path": "docs-vault"
        },
        {
            "name": "Wiki 站点 (.web)",
            "path": ".web"
        }
    ],
    "settings": {
        "files.exclude": {
            "**/.web": true,
            "**/__pycache__": true,
            "**/.ruff_cache": true,
            "**/.pytest_cache": true
        },
        "search.exclude": {
            "**/.web/bin": true,
            "**/.web/content": true,
            "**/.web/public": true,
            "**/.web/resources": true,
            "**/.web/themes": true,
            "**/attachments/diagrams": true
        },
        "files.watcherExclude": {
            "**/.web/content/**": true,
            "**/.web/public/**": true,
            "**/.web/resources/**": true,
            "**/.web/themes/**": true
        }
    },
    "launch": {
        "version": "0.2.0",
        "configurations": [
            {
                "name": "hugo dev",
                "type": "node-terminal",
                "request": "launch",
                "command": "uv run --project .scripts just hugo-dev",
                "cwd": "${workspaceFolder:{{PROJECT_TITLE}}}"
            }
        ]
    },
    "tasks": {
        "version": "2.0.0",
        "tasks": [
            {
                "label": "build diagrams",
                "detail": "编译 docs-vault/diagrams/ 下的 d2 流程图到 docs-vault/attachments/diagrams/",
                "type": "process",
                "command": "uv",
                "args": ["run", "--project", ".scripts", "just", "diagrams"],
                "options": { "cwd": "${workspaceFolder:{{PROJECT_TITLE}}}" },
                "problemMatcher": []
            },
            {
                "label": "hugo build",
                "detail": "执行 pre-docs 钩子、编译流程图、转换 docs-vault 并构建 Hextra 站点",
                "type": "process",
                "command": "uv",
                "args": ["run", "--project", ".scripts", "just", "hugo-build"],
                "options": { "cwd": "${workspaceFolder:{{PROJECT_TITLE}}}" },
                "group": { "kind": "build", "isDefault": true },
                "problemMatcher": []
            },
            {
                "label": "deploy hugo",
                "detail": "构建 Hugo 站点并推送到 deploy.config.toml 配置的服务器",
                "type": "process",
                "command": "uv",
                "args": ["run", "--project", ".scripts", "just", "deploy"],
                "options": { "cwd": "${workspaceFolder:{{PROJECT_TITLE}}}" },
                "problemMatcher": []
            }
        ]
    }
}
