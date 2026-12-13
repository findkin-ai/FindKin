import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, Aperture, ArrowDownRight, ArrowRight, BarChart3, BookOpen, CircuitBoard, Cpu, FlaskConical, Focus, GalleryHorizontalEnd, GitBranch, House, Info, Layers3, Menu, Radar, ScanFace, Search, ShieldAlert, X } from 'lucide-react'
import { count, percent, type Evidence, type Health, type Model } from './api'
import { ErrorBox, Heading, Metric, Note, Panel, Pending, useResource } from './components'
import { Explanation, GalleryPage, IdentitySearch, RobustnessLab, type QueryState } from './workspace'
const Analytics = lazy(() => import('./analytics').then(module => ({ default: module.Analytics })))
import './style.css'

const pages = {
  home: { label: 'Dashboard', icon: House },
  search: { label: 'Identity Search', icon: Search },
  gallery: { label: 'Reference Gallery', icon: GalleryHorizontalEnd },
  explain: { label: 'Explainable AI', icon: Aperture },
  analytics: { label: 'Model Analytics', icon: BarChart3 },
  robustness: { label: 'Robustness Lab', icon: FlaskConical },
  model: { label: 'Model Information', icon: CircuitBoard },
  about: { label: 'About FindKin', icon: Info },
}
type Page = keyof typeof pages
function current(): Page {
  const slug = window.location.hash.slice(1)
  return Object.hasOwn(pages, slug) ? slug as Page : 'home'
}

function Pipeline() {
  const steps = [
    { title: 'Prepare image', text: 'Aligned RGB crop, bicubic resize to 64 × 64, scale to [0, 1].', icon: ScanFace },
    { title: 'Encode features', text: 'Three convolution blocks, 2 × 2 pooling grid, L2-normalized 128-D vector.', icon: Layers3 },
    { title: 'Rank and review', text: 'Cosine against the development gallery, then a fixed gate for human review.', icon: Focus },
  ]
  return <ol className="pipeline">{steps.map(({ title, text, icon: Icon }) => <li key={title}>
    <span className="step-icon"><Icon size={21} /></span><div><strong>{title}</strong><p>{text}</p></div>
  </li>)}</ol>
}

function RadarArt() {
  return <div className="radar-art" aria-hidden="true">
    <span className="radar-grid" /><span className="ring ring-a" /><span className="ring ring-b" />
    <span className="ring ring-c" /><span className="radar-line horizontal" /><span className="radar-line vertical" />
    <span className="radar-sweep" /><span className="radar-center"><Focus size={36} strokeWidth={1.5} /></span>
    <i className="radar-dot dot-a" /><i className="radar-dot dot-b" /><i className="radar-dot dot-c" />
    <span className="radar-corner top-left" /><span className="radar-corner bottom-right" />
  </div>
}

function Home({ health }: { health?: Health }) {
  const evidence = useResource<Evidence>('/evidence')
  const model = useResource<Model>('/model')
  const final = evidence.value?.final
  return <>
    <Heading title="Research dashboard" description="AI341 Deep Neural Networks · Ghulam Ishaq Khan Institute" />
    <section className="hero">
      <div className="hero-copy">
        <p className="hero-context"><Radar size={17} /> FindKin · Research prototype</p>
        <h2>AI-Assisted Identity Retrieval for Search and Rescue</h2>
        <p>Explore how a custom CNN ranks reference candidates and how those rankings hold up under rejection and image degradation.</p>
        <div className="actions"><a className="button hero-primary" href="#search">Start identity search <ArrowRight size={18} /></a>
          <a className="button hero-secondary" href="#analytics">View evidence</a></div>
      </div>
      <RadarArt />
    </section>
    <div className="section-row"><h2>Fresh final evaluation</h2><a href="#analytics" className="text-link">See measured results <ArrowRight size={15} /></a></div>
    {evidence.error ? <ErrorBox text={evidence.error} retry={evidence.retry} /> : !final ? <Pending /> : <div className="metrics">
      <Metric label="Rank-1 retrieval" value={percent(final.retrieval.rank1_accuracy)} detail="100 enrolled queries" icon={<BarChart3 size={20} />} />
      <Metric label="Rank-5 retrieval" value={percent(final.retrieval.recall_at_5)} detail="Frozen CNN · before cutoff" icon={<Activity size={20} />} />
      <Metric label="Correct accepted" value={final.acceptance.correct_known_accepts + ' / ' + final.acceptance.known_count} detail="Enrolled queries at the frozen cutoff" icon={<Focus size={20} />} />
      <Metric label="Unknown false accepts" value={percent(final.acceptance.unknown_far)} detail={final.acceptance.unknown_accepts + ' of ' + final.acceptance.unknown_count + ' unknown queries'} icon={<ShieldAlert size={20} />} />
    </div>}
    <div className="split">
      <Panel title="How retrieval works"><Pipeline /></Panel>
      <Panel title="Active model" note="Local classroom runtime">
        <div className="model-tile"><div className="step-icon"><Cpu size={22} /></div><div><strong>Spatial Triplet CNN</strong><p>Frozen custom PyTorch model</p></div>
          <span className={'status ' + (health?.ready ? 'online' : 'offline')}><i />{health?.ready ? 'Ready' : 'Unavailable'}</span></div>
        <div className="model-data"><div><span>Development gallery</span><strong>{model.value ? model.value.reference_images + ' views · ' + model.value.reference_identities + ' identities' : '—'}</strong></div>
          <div><span>Rejection cutoff</span><strong>{model.value?.cutoff.toFixed(4) ?? '—'}</strong></div>
          <div><span>Query processing</span><strong>Local CPU</strong></div></div>
        <a className="text-link" href="#model">Inspect the model <ArrowRight size={15} /></a>
      </Panel>
    </div>
    <Note title="Educational research prototype">Use ranked candidates as leads for supervised review. The measured rejection and calibration errors preclude autonomous missing-person identification.</Note>
  </>
}

function ModelInfo() {
  const { value, error, retry } = useResource<Model>('/model')
  const stages = [
    ['Input', '3 × 64 × 64', 'RGB, bicubic, pixel values divided by 255'],
    ['Conv block 1', '32 × 32 × 32', '3 × 3 Conv · BatchNorm · ReLU · 2 × 2 MaxPool'],
    ['Conv block 2', '64 × 16 × 16', '3 × 3 Conv · BatchNorm · ReLU · 2 × 2 MaxPool'],
    ['Conv block 3', '128 × 16 × 16', '3 × 3 Conv · BatchNorm · ReLU'],
    ['Adaptive pool', '128 × 2 × 2', 'Preserves location on a coarse grid'],
    ['Projection', '128 values', 'Flatten 512 features · Linear · L2 normalization']
  ]
  return <>
    <Heading title="Model Information" description="Architecture, training protocol and operational limits of the frozen custom CNN." />
    {error ? <ErrorBox text={error} retry={retry} /> : !value ? <Pending /> : <div className="metrics">
      <Metric label="Parameters" value={count(value.parameters)} detail="Frozen inference model" icon={<Cpu size={20} />} />
      <Metric label="Embedding dimensions" value={value.embedding} detail="Unit L2 norm" icon={<Layers3 size={20} />} />
      <Metric label="Training images" value={count(value.training_images)} detail={value.training_identities + ' training identities'} icon={<GalleryHorizontalEnd size={20} />} />
      <Metric label="Selected epoch" value={value.epoch} detail={'Seed ' + value.seed + ' · original validation selection'} icon={<GitBranch size={20} />} />
    </div>}
    <div className="split">
      <Panel title="CNN pipeline" note="Tensor dimensions are channels × height × width.">
        <ol className="architecture">{stages.map(([title, dims, desc]) => <li key={title}><div><strong>{title}</strong><p>{desc}</p></div><code>{dims}</code></li>)}</ol>
      </Panel>
      <Panel title="Training and selection">
        <div className="prose stack"><div><h3>Classification objective</h3><p>Scaled cross-entropy makes embeddings distinguish training identities using a supervised classification head. Only the embedding encoder ships in the demo.</p></div>
          <div><h3>Batch-hard triplet objective</h3><p>For each anchor, the loss pulls its hardest same-identity example closer than its hardest different-identity example, with margin 0.2. For unit embeddings, squared Euclidean distance equals 2 − 2 × cosine. The combined objective adds the triplet loss weighted by 0.5.</p></div>
          <div><h3>Identity-disjoint design</h3><p>Training identities stay separate from validation and final identities. The final cohort came from reserved identities; the app uses two reference views per enrolled development identity.</p></div>
          <div><h3>Frozen operating point</h3><p>Validation selected a cutoff of {value?.cutoff.toFixed(7) ?? '0.8194849'} using an unknown FAR ceiling. The final results quantify how that cutoff transfers to new identities.</p></div></div>
      </Panel>
    </div>
    <Panel title="Model card" note="Intended use · local academic research and classroom demonstration.">
      <div className="prose stack"><p>Experiments use aligned LFW portraits of public figures. The model does not detect or align faces in arbitrary images. Performance varies with input quality, gallery composition and distribution shift. The dataset cannot establish operational accuracy, fairness, or suitability for search and rescue.</p>
        <p>Keep dataset images on the authorized workstation. Uploads are processed in memory for a single request. Candidate scores are cosine similarities, and Grad-CAM provides a spatial attribution for a selected score.</p>
        <p>CPU efficiency comparisons and their measurement scope appear in <a href="#analytics">Model Analytics</a>. Full technical documentation is in the repository’s MODEL_CARD.md.</p>
        {value && <div><h3>Checkpoint SHA-256</h3><code className="digest">{value.checkpoint}</code></div>}</div>
    </Panel>
  </>
}

function About() {
  return <>
    <Heading title="About FindKin" description="A semester research project for AI341 Deep Neural Networks at GIKI." />
    <div className="split">
      <Panel title="Research objectives"><div className="prose stack"><p>Build a custom CNN for retrieval of unseen identities, measure the effect of training objectives and image conditions, and study rejection at an independently selected cutoff.</p>
        <p>FindKin ranks reference candidates to support a human review workflow. The evaluation quantifies what happens when the query identity is enrolled and when it is absent from the gallery.</p>
        <a className="text-link" href="#model">Read the model card <ArrowRight size={15} /></a></div></Panel>
      <Panel title="Project team"><dl className="team"><div><dt>Uroosh Maryam <span>2024650</span></dt><dd>Lead on the documented FindKin implementation and LFW study.</dd></div>
        <div><dt>Emaan Fatima <span>2024154</span></dt><dd>Independent project runs on a separate workstation.</dd></div>
        <div><dt>Mazhar Guftar <span>2024286</span></dt><dd>Independent project runs on a separate workstation.</dd></div></dl></Panel>
    </div>
    <Panel title="Methods and sources"><div className="prose stack">
      <p>FindKin uses the funneled variant of <a href="https://vis-www.cs.umass.edu/lfw/" target="_blank" rel="noreferrer">Labeled Faces in the Wild</a> (Huang et al., 2007). The project defines its own identity-disjoint retrieval protocol. Its results are specific to that protocol.</p>
      <p>Cosine-targeted Grad-CAM adapts the gradient-weighted localization method of Selvaraju et al. (2017) to the similarity of a fixed reference embedding.</p>
      <p>The comparison includes trained and untrained CNNs, corner-color baselines, controlled ablations and image perturbations. The IEEE report and executed analysis notebook are stored in the repository’s report directory.</p>
      <p>AI assistance supported implementation, diagnostics, documentation and presentation. Scores and charts come from local inference or saved experiments.</p>
    </div></Panel>
    <Note title="Scope and limitations">FindKin provides research evidence on aligned LFW portraits. Its false accepts, missed matches and sensitivity to image degradation require supervised interpretation.</Note>
  </>
}

const groups: { label: string; items: Page[] }[] = [
  { label: 'Workspace', items: ['home', 'search', 'gallery', 'explain'] },
  { label: 'Research', items: ['analytics', 'robustness', 'model', 'about'] },
]
function App() {
  const [page, setPage] = useState(current)
  const [open, setOpen] = useState(false)
  const [lastQuery, setLastQuery] = useState<QueryState>()
  const health = useResource<Health>('/health')
  useEffect(() => {
    function navigate() {
      setPage(current()); setOpen(false); window.scrollTo(0, 0)
      document.getElementById('main')?.focus({ preventScroll: true })
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])
  useEffect(() => { document.title = pages[page].label + ' | FindKin' }, [page])
  const active = health.value?.ready && !health.error
  return <div className="shell">
    <button className="skip-link" onClick={() => document.getElementById('main')?.focus()}>Skip to content</button>
    {open && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setOpen(false)} />}
    <aside className={'sidebar ' + (open ? 'open' : '')} id="sidebar">
      <div className="brand-wrap"><a className="brand" href="#home"><span className="brand-icon"><Focus size={25} strokeWidth={2.3} /></span><span>FindKin<small>Research workspace</small></span></a>
        <button className="mobile-close icon-button" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={20} /></button></div>
      <nav aria-label="Primary navigation">{groups.map(group => <div className="nav-group" key={group.label}>
        <p>{group.label}</p>{group.items.map(slug => { const { label, icon: Icon } = pages[slug]
          return <a key={slug} href={'#' + slug} aria-current={page === slug ? 'page' : undefined} onClick={() => setOpen(false)}><Icon size={18} strokeWidth={1.8} />{label}</a>
        })}</div>)}</nav>
      <div className="sidebar-foot"><BookOpen size={17} /><div><strong>AI341 · DNN Project</strong><small>GIKI · Research prototype</small></div></div>
    </aside>
    <div className="main-shell"><header className="topbar">
      <div className="breadcrumb"><button className="mobile-menu icon-button" aria-label="Open navigation" aria-controls="sidebar" aria-expanded={open} onClick={() => setOpen(!open)}><Menu size={22} /></button>
        <span>FindKin</span><span aria-hidden="true">/</span><strong>{pages[page].label}</strong></div>
      <button className={'status ' + (active ? 'online' : 'offline')} onClick={health.retry} title="Refresh model status"><i />{active ? 'Local model ready' : health.value || health.error ? 'Model unavailable' : 'Checking model'}</button>
    </header>
      <main id="main" tabIndex={-1} className="content">
        {page === 'home' && <Home health={health.value} />}
        {page === 'search' && <IdentitySearch lastQuery={lastQuery} setLastQuery={setLastQuery} onExplain={state => { setLastQuery(state); window.location.hash = 'explain' }} />}
        {page === 'gallery' && <GalleryPage />}
        {page === 'explain' && <Explanation query={lastQuery} />}
        {page === 'analytics' && <Suspense fallback={<Pending />}><Analytics /></Suspense>}
        {page === 'robustness' && <RobustnessLab />}
        {page === 'model' && <ModelInfo />}
        {page === 'about' && <About />}
      </main>
      <footer className="footer"><span>FindKin · Local research prototype</span><a href="#about">Project information <ArrowDownRight size={14} /></a></footer>
    </div>
  </div>
}
createRoot(document.getElementById('root')!).render(<App />)
