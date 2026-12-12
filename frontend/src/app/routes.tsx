import type { RouteObject } from 'react-router'
import { Layout } from '../components/Layout'
import { LanguageRedirect } from '../components/LanguageRedirect'
import { AboutPage } from '../pages/AboutPage'
import { ComingSoonPage } from '../pages/ComingSoonPage'
import { ErrorPage } from '../pages/ErrorPage'
import { HomePage } from '../pages/HomePage'
import { NotFoundPage } from '../pages/NotFoundPage'

export const routes: RouteObject[] = [
  { path: '/', element: <LanguageRedirect /> },
  {
    path: '/:lang',
    element: <Layout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'cocktails', element: <ComingSoonPage titleKey="nav.cocktails" /> },
      { path: 'ingredients', element: <ComingSoonPage titleKey="nav.ingredients" /> },
      { path: 'bar', element: <ComingSoonPage titleKey="nav.bar" /> },
      { path: 'about', element: <AboutPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  // Всё, что не начинается с сегмента языка (например, «//example.com/x»), — 404 в раскладке.
  { path: '*', element: <Layout />, errorElement: <ErrorPage /> },
]
