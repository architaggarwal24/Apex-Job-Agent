// frontend/src/components/settings/AgentBadge.jsx
//
// "Sees pages · good for the browser agent" (and the rest) under a model, from lib/agentModel.js.
'use client'
import { badgeFor } from '@/lib/agentModel'

export default function AgentBadge({ info, provider, model }) {
  const b = badgeFor(info, provider, model)
  if (!b) return null
  return (
    <div className={`abadge ${b.tone}`} data-agent-badge={b.tone}>
      {b.vision === true && <span className="abadge-v">vision</span>}
      {b.vision === false && <span className="abadge-v off">text only</span>}
      <span>{b.text}</span>
    </div>
  )
}
