import { useEffect, useState, type ReactNode } from 'react'
import { AlertCircle, ArrowUpRight, CheckCircle2, LoaderCircle, ShieldAlert } from 'lucide-react'
import { api, message, type Candidate, type SearchResult } from './api'

export function useResource<T>(path: string) {
  const [value, setValue] = useState<T>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    api<T>(path, { signal: controller.signal }).then(setValue).catch(error => {
      if (!controller.signal.aborted) setError(message(error))
    })
    return () => controller.abort()
  }, [path, attempt])
  return { value, error, retry: () => setAttempt(current => current + 1) }
}

export function Pending({ children = 'Loading workspace data…' }: { children?: ReactNode }) {
  return <div className="pending" role="status"><LoaderCircle className="spin" size={20} />{children}</div>
}

export function ErrorBox({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="notice error" role="alert"><AlertCircle size={20} /><div><strong>Request needs attention</strong><p>{text}</p>{retry && <button className="text-button" onClick={retry}>Retry</button>}</div></div>
}

export function Heading({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{description}</p></div>{action}</div>
}

export function Panel({ title, note, children, className = '' }: { title: string; note?: string; children: ReactNode; className?: string }) {
  return <section className={'panel ' + className}><div className="panel-heading"><h2>{title}</h2>{note && <p>{note}</p>}</div>{children}</section>
}

export function Note({ title, children }: { title: string; children: ReactNode }) {
  return <div className="notice"><ShieldAlert size={21} /><div><strong>{title}</strong><p>{children}</p></div></div>
}

export function Metric({ label, value, detail, icon }: { label: string; value: ReactNode; detail: string; icon: ReactNode }) {
  return <div className="metric"><span className="metric-icon">{icon}</span><div className="metric-label">{label}</div><strong>{value}</strong><small>{detail}</small></div>
}

export function Decision({ result }: { result: SearchResult }) {
  return <div className={'notice ' + (result.above_cutoff ? 'accepted' : 'rejected')} role="status">
    {result.above_cutoff ? <CheckCircle2 size={21} /> : <ShieldAlert size={21} />}
    <div><strong>{result.above_cutoff ? 'Above cutoff · human review required' : 'Below cutoff · no candidate passes the gate'}</strong>
      <p>Leading cosine {result.candidates[0].score.toFixed(4)} · frozen cutoff {result.cutoff.toFixed(4)}</p></div>
  </div>
}

export function Ranking({ candidates, onExplain }: { candidates: Candidate[]; onExplain?: (row: number) => void }) {
  return <ol className="ranking">{candidates.map((candidate, index) =>
    <li key={candidate.id}><span className="rank">{String(index + 1).padStart(2, '0')}</span>
      <img src={candidate.image} alt={'Development reference for ' + candidate.id} />
      <div className="candidate"><strong>{candidate.id}</strong>
        <meter min={-1} max={1} value={candidate.score} aria-label={'Cosine similarity for ' + candidate.id} /></div>
      <span className="tabular">{candidate.score.toFixed(4)}</span>
      {onExplain && <button type="button" className="icon-button" aria-label={'Explain ' + candidate.id} title="Explain similarity" onClick={() => onExplain(candidate.row)}><ArrowUpRight size={17} /></button>}
    </li>)}</ol>
}
