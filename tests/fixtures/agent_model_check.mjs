// tests/fixtures/agent_model_check.mjs
//
// Run by tests/test_agent_llm.py under Node, next to a copy of frontend/src/lib/agentModel.js.
// Reads {rules, words, models, info} as JSON on stdin; prints what the Settings screen would show.
import { badgeFor, capabilitiesFrom } from './agentModel.mjs'

let raw = ''
process.stdin.on('data', d => { raw += d })
process.stdin.on('end', () => {
  const { rules, words, models, info } = JSON.parse(raw)
  console.log(JSON.stringify({
    caps: Object.fromEntries(models.map(m => [m, capabilitiesFrom(rules, words, m)])),
    tested: badgeFor(info, 'openai', 'gpt-4o'), other: badgeFor(info, 'openai', 'gpt-4.1'), none: badgeFor(info, 'openai', ''),
  }))
})
