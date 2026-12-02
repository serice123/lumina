/** S3 共享组件层统一出口：S4 视图从这里导入，避免散落相对路径 */
export { default as StatusIndicator } from './base/StatusIndicator.vue'
export { default as EmptyState } from './base/EmptyState.vue'
export { default as CollapseToggle } from './base/CollapseToggle.vue'

export { default as QuestionStemBar } from './business/QuestionStemBar.vue'
export { default as AnswerBlock } from './business/AnswerBlock.vue'
export { default as PracticeFeedback } from './business/PracticeFeedback.vue'
export { default as SourceDock } from './business/SourceDock.vue'
export { default as FlashCard } from './business/FlashCard.vue'
export { default as StudyTable } from './business/StudyTable.vue'
export { default as UploadZone } from './business/UploadZone.vue'

export type { StatusKind, StatusIndicatorProps } from './base/StatusIndicator.vue'
export type { EmptyStateProps } from './base/EmptyState.vue'
export type { CollapseToggleProps } from './base/CollapseToggle.vue'
export type { QuestionStemBarProps } from './business/QuestionStemBar.vue'
export type { AnswerBlockProps } from './business/AnswerBlock.vue'
export type {
  PracticeFeedbackProps,
  FeedbackAdvice,
  FeedbackSource,
} from './business/PracticeFeedback.vue'
export type { SourceDockProps, SourceChunk } from './business/SourceDock.vue'
export type { FlashCardProps } from './business/FlashCard.vue'
export type {
  StudyTableProps,
  StudyTableColumn,
  StudyTableRow,
} from './business/StudyTable.vue'
export type { UploadZoneProps } from './business/UploadZone.vue'
