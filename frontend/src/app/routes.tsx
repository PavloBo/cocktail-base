import type { RouteObject } from 'react-router'
import { Layout } from '../components/Layout'
import { LanguageRedirect } from '../components/LanguageRedirect'
import { AboutPage } from '../pages/AboutPage'
import { ComingSoonPage } from '../pages/ComingSoonPage'
import { ErrorPage } from '../pages/ErrorPage'
import { HomePage } from '../pages/HomePage'
import { NotFoundPage } from '../pages/NotFoundPage'

// Каталог и карточки грузятся отдельными чанками: главная открывается быстрее.
const catalogPage = async () => ({
  Component: (await import('../catalog/CatalogPage')).CatalogPage,
})
const cocktailPage = async () => ({
  Component: (await import('../pages/CocktailPage')).CocktailPage,
})
const ingredientsPage = async () => ({
  Component: (await import('../pages/IngredientsPage')).IngredientsPage,
})
const ingredientPage = async () => ({
  Component: (await import('../pages/IngredientPage')).IngredientPage,
})

export const routes: RouteObject[] = [
  { path: '/', element: <LanguageRedirect /> },
  {
    path: '/:lang',
    element: <Layout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'cocktails', lazy: catalogPage },
      { path: 'cocktails/:slug', lazy: cocktailPage },
      { path: 'ingredients', lazy: ingredientsPage },
      { path: 'ingredients/:slug', lazy: ingredientPage },
      { path: 'bar', element: <ComingSoonPage titleKey="nav.bar" /> },
      { path: 'about', element: <AboutPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  // Всё, что не начинается с сегмента языка (например, «//example.com/x»), — 404 в раскладке.
  { path: '*', element: <Layout />, errorElement: <ErrorPage /> },
]
