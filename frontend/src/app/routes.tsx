import type { RouteObject } from 'react-router'
import { Layout } from '../components/Layout'
import { LanguageRedirect } from '../components/LanguageRedirect'
import { CatalogPage } from '../catalog/CatalogPage'
import { AboutPage } from '../pages/AboutPage'
import { CocktailPage } from '../pages/CocktailPage'
import { ComingSoonPage } from '../pages/ComingSoonPage'
import { ErrorPage } from '../pages/ErrorPage'
import { HomePage } from '../pages/HomePage'
import { IngredientPage } from '../pages/IngredientPage'
import { IngredientsPage } from '../pages/IngredientsPage'
import { NotFoundPage } from '../pages/NotFoundPage'

export const routes: RouteObject[] = [
  { path: '/', element: <LanguageRedirect /> },
  {
    path: '/:lang',
    element: <Layout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'cocktails', element: <CatalogPage /> },
      { path: 'cocktails/:slug', element: <CocktailPage /> },
      { path: 'ingredients', element: <IngredientsPage /> },
      { path: 'ingredients/:slug', element: <IngredientPage /> },
      { path: 'bar', element: <ComingSoonPage titleKey="nav.bar" /> },
      { path: 'about', element: <AboutPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  // Всё, что не начинается с сегмента языка (например, «//example.com/x»), — 404 в раскладке.
  { path: '*', element: <Layout />, errorElement: <ErrorPage /> },
]
