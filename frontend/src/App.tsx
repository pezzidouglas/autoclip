import { NavLink, Route, Routes } from "react-router-dom";
import Home from "./pages/Home";
import ProjectPage from "./pages/Project";
import SettingsPage from "./pages/Settings";

export default function App() {
  return (
    <div className="shell">
      <header className="nav">
        <NavLink to="/" className="brand">
          <span className="mark">A</span>
          <strong>AutoClip</strong>
        </NavLink>
        <nav className="nav-links">
          <NavLink to="/" end>
            Studio
          </NavLink>
          <NavLink to="/settings">Settings</NavLink>
          <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
            API
          </a>
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/projects/:id" element={<ProjectPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </div>
  );
}
