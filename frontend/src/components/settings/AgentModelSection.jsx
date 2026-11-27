// frontend/src/components/settings/AgentModelSection.jsx
//
// Settings › AI model › Browser agent: whether it fills the forms (agent_enabled), which provider and model the browser agent thinks with
// (agent_llm_provider / agent_llm_model - empty means the active provider and its model), whether
// that model can see pages (AgentBadge), Test agent, and the most an application may spend on AI
// (agent_cost_cap_usd). The agent's calls go through this server, so the key stays here.
'use client'
import { useEffect, useState } from 'react'
import { api, send } from '@/lib/api'
import { Msg, Section, Toggle } from './AutomationParts'
import { useSettingsForm } from './AutomationTab'
import AgentBadge from './AgentBadge'

export default function AgentModelSection({ settings, providers, reload, owner }) {
  const f = useSettingsForm(settings, ['agent_enabled', 'agent_llm_provider', 'agent_llm_model', 'agent_cost_cap_usd'], reload)
  const [info, setInfo] = useState(null)
  const [test, setTest] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = () => api('/api/settings/agent-model').then(setInfo).catch(() => {})
  useEffect(() => { if (owner) load() }, [owner, settings])
  const list = Object.entries(providers || {})
  const activeId = settings?.llm_provider
  const pid = f.v.agent_llm_provider || activeId
  const p = (providers || {})[pid] || {}
  const modelOf = id => { const q = (providers || {})[id]; return q ? settings?.[q.custom ? `custom_${id.slice(7)}_model` : `${id}_model`] || '' : '' }
  const model = f.v.agent_llm_model || modelOf(pid)
  const models = [...new Set([...(p.models || []), ...(p.extra_models || [])])]
  const runTest = async () => {
    setBusy(true); setTest(null)
    try { await send('/api/settings/agent-model/test', 'POST', { provider: pid, model }); load() }   // the badge shows the result
    catch (e) { setTest({ ok: false, text: e.message }) }
    setBusy(false)
  }
  return (
    <Section id="agent" title="Browser agent" owner={owner}
             hint="The browser agent reads each page from a screenshot, so it needs a model that can see. Its calls go through this server: your computer never holds the key.">
      <Toggle label="Let the browser agent fill the forms (recommended)" name="agent_enabled"
              hint="on your computer's runner; it never presses the final Submit, stays on the job's site, stops after 40 steps, never types a password, and drafts answers it doesn't know for you to check. Off: the built-in form filler only"
              checked={f.v.agent_enabled !== 'false'} onChange={x => f.set('agent_enabled', String(x))} />
      <div className="grid2">
        <div className="fg"><label htmlFor="ag-p">Provider</label>
          <select id="ag-p" className="in" value={f.v.agent_llm_provider} onChange={e => { f.set('agent_llm_provider', e.target.value); f.set('agent_llm_model', '') }}>
            <option value="">Same as above ({(providers || {})[activeId]?.label || activeId})</option>
            {list.filter(([, q]) => q.configured).map(([id, q]) => <option key={id} value={id}>{q.label}</option>)}
          </select></div>
        <div className="fg"><label htmlFor="ag-m">Model</label>
          <input id="ag-m" className="in" list="ag-models" value={f.v.agent_llm_model} placeholder={modelOf(pid) || 'e.g. gpt-4.1-mini'}
                 onChange={e => f.set('agent_llm_model', e.target.value)} spellCheck={false} autoComplete="off" />
          <datalist id="ag-models">{models.map(m => <option key={m} value={m} />)}</datalist>
          <div className="hint">Empty: the provider's own model ({modelOf(pid) || 'none chosen'}).</div></div>
      </div>
      <AgentBadge info={info} provider={pid} model={model} />
      <div className="row" style={{ marginTop: '.5rem' }}>
        <button className="btn" disabled={busy || !model} onClick={runTest}>{busy ? 'Testing the agent…' : 'Test agent'}</button>
        {test && <span className={test.ok ? 'msg-ok' : 'msg-err'} data-agent-test>{test.ok ? '✓ ' : '✗ '}{test.text}</span>}
      </div>
      <div className="fg" style={{ maxWidth: '18rem', marginTop: '1rem' }}><label htmlFor="ag-cap">Stop an application after (US$ of AI use)</label>
        <input id="ag-cap" className="in" type="number" min="0.01" max="5" step="0.05" value={f.v.agent_cost_cap_usd} onChange={e => f.set('agent_cost_cap_usd', e.target.value)} />
        <div className="hint">{info && !info.price.known
          ? 'This model is not on the price list, so the cost is estimated high on purpose.'
          : 'Estimated from the provider\'s published prices. The agent also stops after 80 AI calls.'}</div></div>
      <div className="row auto-save"><button className="btn primary" disabled={!f.dirty.length} onClick={() => f.save()}>Save</button><Msg m={f.m} /></div>
    </Section>
  )
}
