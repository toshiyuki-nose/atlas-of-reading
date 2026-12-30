import { useEffect, useRef, useState } from 'react'
import './desk.css'

const environments = {
  'mysql-dev': ['開発', '専用の開発DBに保存されます'],
  'mysql-test': ['テスト', '停止後も残ります。ボリュームを削除すると消えます'],
  'sqlite-review': ['レビュー', 'APIを停止すると入力内容は消えます'],
}

async function request(path, environment, data, signal) {
  const response = await fetch('/api/' + path, {
    signal,
    cache: 'no-store',
    headers: {
      ...environment && { 'X-Atlas-Environment': environment },
      ...data && { 'Content-Type': 'application/json' },
    },
    ...data && {
      method: 'POST',
      body: JSON.stringify(data),
    },
  })
  if (!response.ok) {
    const error = new Error('API error')
    error.status = response.status
    throw error
  }
  return response.json()
}

function useList(path, revision, environment) {
  const [result, setResult] = useState({})
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    request(path, environment, null, signal).then(({ items }) => {
      if (!Array.isArray(items)) throw new Error('Invalid response')
      if (!signal.aborted) setResult({ path, revision, items })
    }).catch(() => {
      if (!signal.aborted) setResult({ path, revision, failed: true })
    })
    return () => controller.abort()
  }, [path, revision, environment])
  return result.path === path && result.revision === revision ? result : {}
}

const labels = { notes: 'メモ', books: '書籍', themes: 'テーマ' }

function Editor({ environment, kind, books, themes, selected, onClose, onSaved }) {
  const dialog = useRef(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  async function submit(event) {
    event.preventDefault()
    if (saving) return
    const form = new FormData(event.currentTarget)
    const data = Object.fromEntries([...form].map(([key, value]) => [key, value.trim() || null]))
    if (kind === 'notes') {
      data.book_id = Number(data.book_id) || null
      data.theme_ids = form.getAll('theme_ids').map(Number)
    }
    const required = { books: 'title', themes: 'name', notes: 'content' }
    if (!data[required[kind]]) return setError('必須項目に空白以外の文字を入力してください。')
    setSaving(true)
    try {
      await request(kind, environment, data)
      onSaved(kind)
    } catch (e) {
      setSaving(false)
      setError({
        412: '接続環境が変わったため保存しませんでした。画面を再読み込みしてください。',
        409: 'データが競合しました。同じ名前が登録されていないか確認してください。',
        422: '入力内容を確認してください。',
        404: '指定した書籍またはテーマが見つかりません。',
      }[e.status] || '保存結果を確認できません。再登録の前に一覧を確認してください。')
    }
  }

  return <dialog ref={dialog} aria-labelledby="editor-title" onCancel={e => saving ? e.preventDefault() : onClose()}>
    <form onSubmit={submit}>
      <h2 id="editor-title">{labels[kind]}を追加</h2>
      <small>{environments[environment].join(' · ')}</small>
      {kind === 'books' && <label>書名（必須）<input name="title" maxLength={300} required /></label>}
      {kind === 'themes' && <>
        <label>テーマ名（必須）<input name="name" maxLength={200} required /></label>
        <label>説明<textarea name="description" rows={3} maxLength={16000} /></label>
      </>}
      {kind === 'notes' && <>
        <label>書籍<select name="book_id">
          <option value="">指定なし</option>
          {books.map(b => <option key={b.id} value={b.id}>{b.title}</option>)}
        </select></label>
        <div className="pair">
          <label>見出し<input name="title" maxLength={200} /></label>
          <label>ページ・章<input name="location" maxLength={100} /></label>
        </div>
        <label>本文（必須）<textarea name="content" rows={5} maxLength={16000} required /></label>
        <fieldset><legend>テーマ（複数選択可）</legend>
          {themes.length === 0 && '登録済みのテーマはありません。'}
          {themes.map(t => <label key={t.id}><input type="checkbox" name="theme_ids" value={t.id}
            defaultChecked={selected === t.id} /> {t.name}</label>)}
        </fieldset>
      </>}
      {error && <p role="alert">{error}</p>}
      <footer>
        <button type="button" disabled={saving} onClick={onClose}>キャンセル</button>
        <button className="primary" disabled={saving}>{saving ? '保存中…' : '保存する'}</button>
      </footer>
    </form>
  </dialog>
}

export default function ReadingDesk() {
  const [environment, setEnvironment] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    request('health/db', null, null, signal).then(result => {
      if (result.status !== 'ok' || typeof result.environment !== 'string'
          || !Object.hasOwn(environments, result.environment)) throw new Error('Unknown environment')
      if (!signal.aborted) setEnvironment(result.environment)
    }).catch(() => {
      if (!signal.aborted) setEnvironment(false)
    })
    return () => controller.abort()
  }, [])
  if (environment === null) return <main role="status">接続環境を確認しています…</main>
  if (!environment) return <main>
    <h1>Atlas of Reading</h1>
    <p role="alert">接続環境を確認できないため、閲覧と保存を停止しました。</p>
    <button onClick={() => window.location.reload()}>再読み込み</button>
  </main>
  return <Desk environment={environment} />
}

function Desk({ environment }) {
  const [label, retention] = environments[environment]
  const [selected, select] = useState(null)
  const [editor, edit] = useState(null)
  const [revision, refresh] = useState(0)
  const [message, notify] = useState('')
  const themes = useList('themes', revision, environment)
  const books = useList('books', revision, environment)
  const notes = useList(selected ? 'themes/' + selected + '/notes' : 'notes', revision, environment)
  const theme = themes.items?.find(t => t.id === selected)
  const failed = themes.failed || books.failed || notes.failed

  function saved(kind) {
    edit(null)
    if (kind === 'notes') select(null)
    notify(labels[kind] + 'を保存しました。')
    refresh(v => v + 1)
  }

  return <main>
    <header>
      <div><h1>Atlas of Reading</h1><p>Reading as a way to map the world.</p></div>
      <button className="primary" disabled={!books.items || !themes.items} onClick={() => edit('notes')}>＋ メモを書く</button>
    </header>
    <div className="environment" data-mode={environment}>
      <strong>{label}</strong><span>{retention}。架空データ専用です。</span>
    </div>
    <div role="status">{message}</div>
    {failed && <p role="alert">一覧を取得できません。接続環境を切り替えた場合は画面を再読み込みしてください。
      <button onClick={() => refresh(v => v + 1)}>再試行</button></p>}
    <div className="layout">
      <aside>
        <div className="row"><h2>テーマ</h2><button disabled={!themes.items} onClick={() => edit('themes')}>＋ テーマ</button></div>
        <nav aria-label="テーマで絞り込み">
          <button aria-pressed={!selected} onClick={() => select(null)}>すべてのメモ</button>
          {themes.items?.map(t => <button key={t.id} aria-pressed={selected === t.id} onClick={() => select(t.id)}>{t.name}</button>)}
        </nav>
        {themes.items?.length === 0 && <p>テーマは未登録です。</p>}
        <div className="row"><h2>本棚</h2><button disabled={!books.items} onClick={() => edit('books')}>＋ 書籍</button></div>
        {books.items?.length === 0 && <p>書籍は未登録です。</p>}
        <ul>{books.items?.map(b => <li key={b.id}>{b.title}</li>)}</ul>
      </aside>
      <section>
        <div className="row"><h2>{selected ? theme?.name || 'テーマ別メモ' : 'すべてのメモ'}</h2>
          {notes.items && <small>{notes.items.length} 件</small>}</div>
        {theme?.description && <p>{theme.description}</p>}
        {!notes.items && !notes.failed && <p>読み込み中…</p>}
        {notes.items?.length === 0 && <p className="empty">{selected ? 'このテーマのメモはまだありません。' : '最初のメモを書いて、読書の気づきを残しましょう。'}</p>}
        {notes.items?.map(n => <article key={n.id}>
          <small>{[n.book_title, n.location, n.created_at?.slice(0, 10)].filter(Boolean).join('　·　')}</small>
          {n.title && <h3>{n.title}</h3>}
          <p>{n.content}</p>
          {n.themes.length ? (
            <ul className="note-tags" aria-label="このメモのテーマ">
              {n.themes.map(tag => (
                <li key={tag.id} className={tag.id === selected ? 'selected' : undefined}>
                  {tag.name}
                </li>
              ))}
            </ul>
          ) : <small className="untagged">未分類</small>}
        </article>)}
      </section>
    </div>
    {editor && <Editor environment={environment} kind={editor} books={books.items} themes={themes.items} selected={selected}
      onClose={() => edit(null)} onSaved={saved} />}
  </main>
}
