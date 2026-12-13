import type { RouteObject } from 'react-router'
import { Layout } from '../components/Layout'
import { LanguageRedirect } from '../components/LanguageRedirect'
import { AboutPage } from '../pages/AboutPage'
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
const barPage = async () => ({ Component: (await import('../bar/BarPage')).BarPage })
const account =
  (name: 'LoginPage' | 'RegisterPage' | 'ResetPasswordPage' | 'VerifyEmailPage' | 'ProfilePage') =>
  async () => ({ Component: (await import('../account'))[name] })
const favoritesPage = async () => ({
  Component: (await import('../personal/FavoritesPage')).FavoritesPage,
})
const shoppingListPage = async () => ({
  Component: (await import('../personal/ShoppingListPage')).ShoppingListPage,
})
const myRecipesPage = async () => ({
  Component: (await import('../recipes/MyRecipesPage')).MyRecipesPage,
})
const newRecipePage = async () => ({
  Component: (await import('../recipes/RecipeFormPage')).NewRecipePage,
})
const editRecipePage = async () => ({
  Component: (await import('../recipes/RecipeFormPage')).EditRecipePage,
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
      { path: 'bar', lazy: barPage },
      { path: 'favorites', lazy: favoritesPage },
      { path: 'shopping-list', lazy: shoppingListPage },
      { path: 'my-recipes', lazy: myRecipesPage },
      { path: 'my-recipes/new', lazy: newRecipePage },
      { path: 'my-recipes/:id/edit', lazy: editRecipePage },
      { path: 'login', lazy: account('LoginPage') },
      { path: 'register', lazy: account('RegisterPage') },
      { path: 'reset-password', lazy: account('ResetPasswordPage') },
      { path: 'verify-email', lazy: account('VerifyEmailPage') },
      { path: 'profile', lazy: account('ProfilePage') },
      { path: 'about', element: <AboutPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  // Всё, что не начинается с сегмента языка (например, «//example.com/x»), — 404 в раскладке.
  { path: '*', element: <Layout />, errorElement: <ErrorPage /> },
]
