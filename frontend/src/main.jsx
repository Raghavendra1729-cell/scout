import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './styles/fonts.css'
import './styles/base.css'
import './styles/shell.css'
import './styles/home.css'
import './styles/candidate.css'
import './styles/job.css'
import './styles/public.css'

createRoot(document.getElementById('root')).render(<App />)
