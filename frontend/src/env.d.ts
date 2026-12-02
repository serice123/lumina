/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

/* markdown-it 未随包提供类型，这里只声明本项目用到的构造参数与 render */
declare module 'markdown-it' {
  interface MarkdownItOptions {
    html?: boolean
    linkify?: boolean
    breaks?: boolean
  }
  class MarkdownIt {
    constructor(options?: MarkdownItOptions)
    render(text: string): string
  }
  export default MarkdownIt
}
