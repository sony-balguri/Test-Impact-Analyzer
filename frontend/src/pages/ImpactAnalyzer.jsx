import React, { useState } from 'react'
import { FiZap, FiUpload, FiDownload, FiDatabase } from 'react-icons/fi'
import toast from 'react-hot-toast'
import ConfidenceScore from '../components/ConfidenceScore'
import MetricCard from '../components/MetricCard'
import ChangesTable from '../components/ChangesTable'
import RecommendedTestsTable from '../components/RecommendedTestsTable'
import { analyzeImpact, getSample } from '../services/api'

const readFile = (file) =>
  new Promise((res, rej) => {
    const r = new FileReader()
    r.onload = () => res(r.result)
    r.onerror = rej
    r.readAsText(file)
  })

const download = (content, name, type = 'text/plain') => {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

function DomInput({ label, value, onChange }) {
  return (
    <div className="flex-1 min-w-[280px]">
      <div className="flex items-center justify-between mb-1">
        <label className="text-sm font-medium text-gray-700">{label}</label>
        <label className="btn-outline cursor-pointer text-xs">
          <FiUpload /> Upload
          <input type="file" accept=".html,.htm,.txt" className="hidden"
            onChange={async (e) => e.target.files[0] && onChange(await readFile(e.target.files[0]))} />
        </label>
      </div>
      <textarea className="dom-textarea" value={value} onChange={(e) => onChange(e.target.value)}
        placeholder="Paste captured DOM HTML here..." />
    </div>
  )
}

function Panel({ title, children, right }) {
  return (
    <div className="panel-card">
      <div className="panel-header"><h2>{title}</h2>{right}</div>
      <div className="p-4">{children}</div>
    </div>
  )
}

export default function ImpactAnalyzer() {
  const [oldDom, setOldDom] = useState('')
  const [newDom, setNewDom] = useState('')
  const [suite, setSuite] = useState(null)          // File or string
  const [suiteName, setSuiteName] = useState('')
  const [useAi, setUseAi] = useState(true)
  const [threshold, setThreshold] = useState(40)
  const [selectionMode, setSelectionMode] = useState('union')
  const [expectedTests, setExpectedTests] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)

  const loadSample = async () => {
    try {
      const s = await getSample()
      setOldDom(s.old_dom); setNewDom(s.new_dom)
      setSuite(s.test_suite); setSuiteName(s.test_suite_name)
      setExpectedTests(s.expected_tests)
      toast.success('Sample loaded')
    } catch {
      toast.error('Could not load sample (is the API running on :8001?)')
    }
  }

  const handleAnalyze = async () => {
    if (!oldDom.trim() || !newDom.trim()) return toast.error('Provide both old and new DOM')
    if (!suite) return toast.error('Upload a test suite')
    setLoading(true)
    try {
      const data = await analyzeImpact({
        oldDom, newDom, testSuite: suite, testSuiteName: suiteName,
        useAi, threshold, selectionMode, expectedTests,
      })
      setResult(data)
      if (data.ai_error) toast('AI unavailable - rule-based results shown', { icon: '⚠️' })
      else toast.success('Impact analysis complete')
    } catch (err) {
      toast.error(err.response?.data?.detail || err.message)
    } finally {
      setLoading(false)
    }
  }

  const s = result?.stats
  const ev = result?.evaluation
  const expectedList = expectedTests.split(/[\s,]+/).filter(Boolean)

  return (
    <div className="space-y-5">
      <Panel title="Inputs" right={
        <button onClick={loadSample} className="text-white/90 hover:text-white text-xs flex items-center gap-1">
          <FiDatabase /> Load sample
        </button>}>
        <div className="flex flex-wrap gap-4">
          <DomInput label="Old DOM (baseline)" value={oldDom} onChange={setOldDom} />
          <DomInput label="New DOM (modified)" value={newDom} onChange={setNewDom} />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mt-4 items-end">
          <div>
            <label className="text-sm font-medium text-gray-700 block mb-1">Test suite</label>
            <label className="btn-secondary cursor-pointer text-sm justify-center">
              <FiUpload /> {suiteName || 'Upload .json / .xlsx / .csv / .txt'}
              <input type="file" accept=".json,.xlsx,.xls,.csv,.txt,.md" className="hidden"
                onChange={(e) => { const f = e.target.files[0]; if (f) { setSuite(f); setSuiteName(f.name) } }} />
            </label>
          </div>
          <div>
            <label className="text-sm font-medium text-gray-700 block mb-1">Relevance threshold: {threshold}</label>
            <input type="range" min="10" max="90" step="5" value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))} className="w-full" />
          </div>
          <div>
            <label className="text-sm font-medium text-gray-700 block mb-1">Selection mode</label>
            <select className="input-field" value={selectionMode} onChange={(e) => setSelectionMode(e.target.value)}>
              <option value="union">AI + Rule (safest)</option>
              <option value="ai">AI only</option>
              <option value="rule">Rule only</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm text-gray-700 pb-2">
            <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />
            Use AI (Groq)
          </label>
        </div>

        <div className="mt-4">
          <label className="text-sm font-medium text-gray-700 block mb-1">
            Expected impacted tests <span className="text-gray-400 font-normal">(optional - for model evaluation, e.g. TC-001, TC-004)</span>
          </label>
          <input className="input-field" value={expectedTests} onChange={(e) => setExpectedTests(e.target.value)} />
        </div>

        <div className="flex justify-end mt-4">
          <button onClick={handleAnalyze} disabled={loading} className="btn-primary disabled:opacity-60">
            <FiZap /> {loading ? 'Analyzing...' : 'Analyze Impact'}
          </button>
        </div>
      </Panel>

      {result && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <MetricCard label="DOM changes" value={s.total_changes}
              sub={`${s.by_severity.High} high / ${s.by_severity.Medium} medium`} />
            <MetricCard label="Tests to run" value={`${s.selected_tests} / ${s.total_tests}`} tone="text-red-600" />
            <MetricCard label="Execution saved" value={`${s.reduction_pct}%`} tone="text-green-600" />
            <MetricCard label="New tests needed" value={result.new_tests_needed.length} />
            <MetricCard label="Engine" value={result.ai_used ? 'AI + Rules' : 'Rules'} sub={`${s.duration_sec}s`} />
          </div>

          <Panel title="Summary" right={
            <div className="flex gap-2">
              <button className="text-white/90 hover:text-white text-xs flex items-center gap-1"
                onClick={() => download(result.recommended_tests.map((t) => t.test_id).join('\n'), 'selected_tests.txt')}>
                <FiDownload /> selected_tests.txt
              </button>
              <button className="text-white/90 hover:text-white text-xs flex items-center gap-1"
                onClick={() => download(JSON.stringify(result, null, 2), 'impact_report.json', 'application/json')}>
                <FiDownload /> Report JSON
              </button>
            </div>}>
            <ConfidenceScore score={result.confidence.score} />
            <p className="text-sm text-gray-700">{result.summary}</p>
          </Panel>

          {ev && (
            <Panel title="Model Evaluation">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <MetricCard label="Precision" value={`${ev.precision}%`} />
                <MetricCard label="Recall" value={`${ev.recall}%`} />
                <MetricCard label="F1" value={`${ev.f1}%`} />
                <MetricCard label="Accuracy" value={`${ev.accuracy}%`} />
              </div>
              <div className="text-sm mt-3 space-y-1">
                <div><b>Missed:</b> {ev.false_negatives.join(', ') || '-'}</div>
                <div><b>Extra:</b> {ev.false_positives.join(', ') || '-'}</div>
              </div>
            </Panel>
          )}

          <Panel title={`Impacted Functionalities (${result.impacted_components.length})`}>
            <div className="grid md:grid-cols-2 gap-3">
              {result.impacted_components.map((c, i) => (
                <div key={i} className="border border-gray-200 rounded-lg p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-sm">{c.functionality}</span>
                    <span className={c.risk === 'High' ? 'badge-high' : c.risk === 'Medium' ? 'badge-medium' : 'badge-low'}>{c.risk}</span>
                  </div>
                  <div className="text-xs text-gray-500 mt-1">{c.component} · {c.change_ids.join(', ')}</div>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {c.qa_areas.map((a) => <span key={a} className="bg-slate-100 text-slate-700 px-2 py-0.5 rounded text-[11px]">{a}</span>)}
                  </div>
                  <p className="text-xs text-gray-700 mt-2">{c.reason}</p>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title={`Recommended Tests (${result.recommended_tests.length})`}>
            <RecommendedTestsTable tests={result.recommended_tests} expected={expectedList} />
          </Panel>

          <Panel title={`Detected DOM Changes (${result.changes.length})`}>
            <ChangesTable changes={result.changes} />
          </Panel>

          {result.new_tests_needed.length > 0 && (
            <Panel title="New Tests Needed">
              <ul className="text-sm space-y-1">
                {result.new_tests_needed.map((n, i) => (
                  <li key={i}>• <b>{n.title}</b> <span className="text-gray-500">({n.change_ids.join(', ')})</span> - {n.reason}</li>
                ))}
              </ul>
            </Panel>
          )}

          <Panel title={`Skipped Tests (${result.skipped_tests.length})`}>
            <div className="flex flex-wrap gap-2 text-xs">
              {result.skipped_tests.map((t) => (
                <span key={t.test_id} className="bg-gray-100 px-2 py-1 rounded" title={t.title}>{t.test_id}</span>
              ))}
            </div>
          </Panel>
        </>
      )}
    </div>
  )
}
