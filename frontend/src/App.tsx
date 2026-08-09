import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { Toaster } from "@/components/ui/sonner";
import { ArticleDetail } from "@/pages/ArticleDetail";
import { Articles } from "@/pages/Articles";
import { Assistant } from "@/pages/Assistant";
import { Dashboard } from "@/pages/Dashboard";
import { Export } from "@/pages/Export";
import { Prompts } from "@/pages/Prompts";
import { Search } from "@/pages/Search";
import { Settings } from "@/pages/Settings";
import { Import } from "@/pages/Import";
import { Review } from "@/pages/Review";
import { Sources } from "@/pages/Sources";
import { Taxonomy } from "@/pages/Taxonomy";

export default function App() {
  return (
    <>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/articles" element={<Articles />} />
          <Route path="/review" element={<Review />} />
          <Route path="/import" element={<Import />} />
          <Route path="/search" element={<Search />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/export" element={<Export />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/articles/:id" element={<ArticleDetail />} />
          <Route path="/taxonomy" element={<Taxonomy />} />
          <Route path="/prompts" element={<Prompts />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      <Toaster />
    </>
  );
}
