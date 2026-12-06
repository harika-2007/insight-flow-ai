import { AppShell } from "./components/layout/AppShell";
import { KnowledgePage } from "./features/knowledge/KnowledgePage";
import { OverviewPage } from "./features/overview/OverviewPage";
import { SqlIntelligencePage } from "./features/sql/SqlIntelligencePage";
import { useHashRoute } from "./hooks/useHashRoute";
import { useReadiness } from "./hooks/useReadiness";

export default function App() {
  const status = useReadiness();
  const { route, navigate } = useHashRoute();

  return (
    <AppShell status={status} route={route} onNavigate={navigate}>
      {route === "sql" ? (
        <SqlIntelligencePage status={status} />
      ) : route === "knowledge" ? (
        <KnowledgePage status={status} />
      ) : (
        <OverviewPage status={status} />
      )}
    </AppShell>
  );
}
