import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import "./index.css";
import { Layout } from "./components/Layout";
import { EmptyState } from "./components/States";
import { MetaProvider } from "./lib/meta";
import { ThemeProvider } from "./lib/theme";
import { HomePage } from "./pages/HomePage";
import { PlayerPage } from "./pages/PlayerPage";
import { UndervaluedPage } from "./pages/UndervaluedPage";
import { ComparePage } from "./pages/ComparePage";
import { PredictPage } from "./pages/PredictPage";
import { AboutPage } from "./pages/AboutPage";

function NotFound() {
  return (
    <div className="panel">
      <EmptyState title="გვერდი ვერ მოიძებნა" action={<Link to="/" className="btn-primary">მთავარ გვერდზე დაბრუნება</Link>}>
        მისამართი არასწორია ან გვერდი აღარ არსებობს.
      </EmptyState>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider>
    <BrowserRouter>
      <MetaProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="player/:id" element={<PlayerPage />} />
            <Route path="undervalued" element={<UndervaluedPage />} />
            <Route path="compare" element={<ComparePage />} />
            <Route path="predict" element={<PredictPage />} />
            <Route path="about" element={<AboutPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </MetaProvider>
    </BrowserRouter>
    </ThemeProvider>
  </React.StrictMode>,
);
