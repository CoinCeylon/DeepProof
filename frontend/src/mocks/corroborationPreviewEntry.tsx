import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'
import { AppLayout } from '../components/layout/AppLayout'
import { Preview } from './corroborationPreview'

if (import.meta.env.DEV) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <MemoryRouter initialEntries={['/inbox']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="*" element={<Preview />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </StrictMode>,
  )
}
