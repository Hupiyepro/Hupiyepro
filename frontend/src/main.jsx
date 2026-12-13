import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './LiquidGlass.css'
import App from './App.jsx'
import { NotificationProvider, NotificationViewport } from './NotificationContext.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <NotificationProvider>
      <App />
      <NotificationViewport />
    </NotificationProvider>
  </StrictMode>,
)
