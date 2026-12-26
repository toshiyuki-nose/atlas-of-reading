import './App.css'

function App() {
  const themes = [
    {
      id: 1,
      name: '教育',
      description: '教育・学習・人材育成に関する読書テーマ',
    },
    {
      id: 2,
      name: '気候変動',
      description: '環境・サステナビリティに関する読書テーマ',
    },
  ]

  return (
    <main>
      <header>
        <h1>Atlas of Reading</h1>
        <p>Reading as a way to map the world.</p>
      </header>

      <section>
        <h2>Themes</h2>

        <div className="theme-list">
          {themes.map((theme) => (
            <article className="theme-card" key={theme.id}>
              <h3>{theme.name}</h3>
              <p>{theme.description}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  )
}

export default App