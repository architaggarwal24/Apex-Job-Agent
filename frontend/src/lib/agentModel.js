// frontend/src/lib/agentModel.js
//
// Can a model drive the browser agent? The rules and words come from the server
// (GET /api/settings/agent-model: core/agent_llm.py RULES and AGENT_WORDS) so there is one
// list; this is the same first-match-wins search over them. Plain JS for Node tests.
export function capabilitiesFrom(rules, words, model) {
  const m = String(model || '')
  for (const [pattern, vision, agent] of rules || []) {
    if (new RegExp(pattern, 'i').test(m)) {
      const key = agent === 'no' ? (vision ? 'no_weak' : 'no_text') : agent
      return { vision, agent, words: (words || {})[key] || '' }
    }
  }
  return { vision: null, agent: 'unknown', words: (words || {}).unknown || '' }
}

// The badge for a provider + model: the known list, overridden by a Test agent result for exactly that pair.
export function badgeFor(info, provider, model) {
  if (!info || !model) return null
  const cap = capabilitiesFrom(info.rules, info.words, model)
  const t = info.test
  if (t && t.provider === provider && t.model === model) {
    return { tone: t.ok ? 'good' : 'bad', vision: cap.vision, text: t.ok ? `✓ Agent test passed · ${t.detail}` : `✗ Agent test failed · ${t.detail}` }
  }
  const tone = cap.agent === 'good' ? 'good' : cap.agent === 'ok' ? 'ok' : cap.agent === 'no' ? 'bad' : 'unknown'
  return { tone, vision: cap.vision, text: cap.words }
}
