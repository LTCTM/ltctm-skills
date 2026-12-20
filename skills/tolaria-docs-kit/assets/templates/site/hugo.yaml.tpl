baseURL: "/"
title: "{{PROJECT_TITLE}}"
locale: "zh-CN"
defaultContentLanguage: "zh-cn"
hasCJKLanguage: true
enableRobotsTXT: true
theme: hextra

module:
  hugoVersion:
    extended: true
    min: "0.146.0"

outputFormats:
  llms:
    name: llms
    baseName: llms
    mediaType: text/plain
    isPlainText: true
  markdown:
    name: markdown
    baseName: index
    mediaType: text/markdown
    isPlainText: true
    ugly: true
outputs:
  home: [html, llms, markdown]
  page: [html, markdown]
  section: [html, markdown]

disableKinds:
  - taxonomy
  - term

menu:
  main:
    - name: 搜索
      weight: 1
      params:
        type: search
{{REPO_MENU}}

params:
  description: "{{SITE_DESCRIPTION}}"
  navbar:
    displayTitle: true
    displayLogo: false
  theme:
    default: system
    displayToggle: true
  search:
    enable: true
    type: flexsearch
  displayUpdatedDate: true
  dateFormat: "2006年1月2日"
  page:
    displayPagination: true
    contextMenu:
      enable: true
      links:
        # q 参数是「请阅读 {markdown_url} 以便我就此页面提问。」的 URL 编码
        - name: 在 DeepSeek 中打开
          url: "https://chat.deepseek.com/?q=%E8%AF%B7%E9%98%85%E8%AF%BB%20{markdown_url}%20%E4%BB%A5%E4%BE%BF%E6%88%91%E5%B0%B1%E6%AD%A4%E9%A1%B5%E9%9D%A2%E6%8F%90%E9%97%AE%E3%80%82"
          icon: sparkles
        - name: 在通义千问中打开
          url: "https://www.qianwen.com/chat/?q=%E8%AF%B7%E9%98%85%E8%AF%BB%20{markdown_url}%20%E4%BB%A5%E4%BE%BF%E6%88%91%E5%B0%B1%E6%AD%A4%E9%A1%B5%E9%9D%A2%E6%8F%90%E9%97%AE%E3%80%82"
          icon: chat
  footer:
    displayCopyright: false
    displayPoweredBy: true
  externalLinkDecoration: true

markup:
  goldmark:
    renderer:
      unsafe: true
  highlight:
    noClasses: false

enableInlineShortcodes: true
