export type BriefingStatus = 'pending' | 'generating' | 'ready' | 'failed'

export interface BriefingSection {
  title: string
  content: string
  source: string
}

export interface Briefing {
  briefingId: string
  userId: string
  targetDate: string
  status: BriefingStatus
  sections: BriefingSection[]
  summary: string
  createdAt: string
  updatedAt: string
  error?: string
}
