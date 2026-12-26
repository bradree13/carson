import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { BatchesHubPage } from './pages/BatchesHubPage';
import { BatchWorkspacePage } from './pages/BatchWorkspacePage';
import { BrewSchedulePage } from './pages/BrewSchedulePage';
import { DashboardPage } from './pages/DashboardPage';
import { EquipmentPage } from './pages/EquipmentPage';
import { InventoryDetailPage } from './pages/InventoryDetailPage';
import { InventoryPage } from './pages/InventoryPage';
import { LibraryPage } from './pages/LibraryPage';
import { OrderListPage } from './pages/OrderListPage';
import { RecipeDetailPage } from './pages/RecipeDetailPage';
import { RecipeEditorPage } from './pages/RecipeEditorPage';
import { RecipesPage } from './pages/RecipesPage';
import { AskCarsonPage } from './pages/AskCarsonPage';
import { SettingsPage } from './pages/SettingsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppShell>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/library" element={<LibraryPage />} />
            <Route path="/recipes" element={<RecipesPage />} />
            <Route path="/recipes/new" element={<RecipeEditorPage />} />
            <Route path="/recipes/:id" element={<RecipeDetailPage />} />
            <Route path="/recipes/:id/edit" element={<RecipeEditorPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/inventory/:id" element={<InventoryDetailPage />} />
            <Route path="/batches" element={<BatchesHubPage />} />
            <Route path="/batches/schedule" element={<BrewSchedulePage />} />
            <Route path="/batches/orders" element={<OrderListPage />} />
            <Route path="/batches/:id" element={<BatchWorkspacePage />} />
            <Route path="/equipment" element={<EquipmentPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/ask-carson" element={<AskCarsonPage />} />
          </Routes>
        </AppShell>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
