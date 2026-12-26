import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import ReadingDesk from './ReadingDesk.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ReadingDesk />
  </StrictMode>,
)
