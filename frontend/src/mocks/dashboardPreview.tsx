import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import {
  MemoryRouter,
  Routes,
  Route,
} from 'react-router'

import { AppLayout } from '../components/layout/AppLayout'
import { DashboardContent } from '../pages/DashboardPage'
import { mockDashboardResponse } from './dashboardMockData'

import '../index.css'

if (import.meta.env.DEV) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <MemoryRouter initialEntries={['/dashboard']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route
              path="/dashboard"
              element={
                <DashboardContent
                  state={{
                    status: 'success',
                    data: mockDashboardResponse,
                  }}
                  refresh={() => {}}
                />
              }
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </StrictMode>,
  )
}
