/**
 * 后端 API 地址的唯一配置点。
 * 默认值与 README 中的 uvicorn --port 8000 一致；
 * 本地如需覆盖，复制 frontend/.env.example 为 .env.local 并设置 VITE_API_BASE_URL。
 */
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

/**
 * 单用户模式：本项目仅本人本机使用，所有数据归属该用户。
 * 这是有意的设计选择，不是遗漏鉴权；后端各接口同样固定 user_id=1。
 */
export const SINGLE_USER_ID = 1
