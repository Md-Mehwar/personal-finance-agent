export type AgentValue = null | string | number | boolean | AgentValue[] | { [key: string]: AgentValue }
export type AgentData = Record<string, AgentValue>

export interface AgentPreferences {
  enabled: boolean
  timezone: string
  priority: 'balanced' | 'reduce_spending' | 'build_savings'
  available: boolean
  external_provider: boolean
  simulated: boolean
}

export interface Conversation {
  id: string
  title: string
  updated_at: string
}

export interface ToolEvent {
  tool: string
  label: string
  status: 'completed' | 'failed' | 'proposed'
}

export interface ResultBlock {
  title: string
  data: AgentData
}

export interface Proposal {
  id: string
  status: string
  expires_at: string
  preview: Array<{ action: string; before: AgentData | null; after: AgentData | null; destructive: boolean }>
  ledger_change: Record<string, number>
  result: AgentData | null
}

export interface AgentMessage {
  id: number
  role: 'assistant' | 'user' | 'event'
  text: string
  details: {
    status?: string
    events?: ToolEvent[]
    blocks?: ResultBlock[]
    approval_id?: string
  }
  created_at: string
}

export interface ConversationDetail extends Conversation {
  messages: AgentMessage[]
  approvals: Proposal[]
  active: boolean
  activity: ToolEvent[]
  older_messages: boolean
}

export interface Activity {
  id: number
  conversation_id: string
  title: string
  timestamp: string
  status: string
  events: ToolEvent[]
}
