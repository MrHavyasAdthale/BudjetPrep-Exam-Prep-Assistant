import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import BudgetYearSpeechSelection from './pages/BudgetYearSpeechSelection';
import DashboardAnalytics from './pages/DashboardAnalytics';
import ExamResultsReview from './pages/ExamResultsReview';
import ExamSetupRules from './pages/ExamSetupRules';
import ExaminationScreen from './pages/ExaminationScreen';
import LoginSignUp from './pages/LoginSignUp';
import SourceViewer from './pages/SourceViewer';
import StudySummaryView from './pages/StudySummaryView';
import TopicSelection from './pages/TopicSelection';
import YearByYearTopicTimeline from './pages/YearByYearTopicTimeline';
import { AuthProvider } from './auth/AuthProvider';
import RequireAuth from './auth/RequireAuth';

export default function App() {
  return (
    <AuthProvider>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/login" element={<LoginSignUp />} />
        <Route path="/dashboard" element={<RequireAuth><DashboardAnalytics /></RequireAuth>} />
        <Route path="/study" element={<RequireAuth><BudgetYearSpeechSelection /></RequireAuth>} />
        <Route path="/topics" element={<RequireAuth><TopicSelection /></RequireAuth>} />
        <Route path="/summary" element={<RequireAuth><StudySummaryView /></RequireAuth>} />
        <Route path="/source" element={<RequireAuth><SourceViewer /></RequireAuth>} />
        <Route path="/exam/setup" element={<RequireAuth><ExamSetupRules /></RequireAuth>} />
        <Route path="/exam" element={<RequireAuth><ExaminationScreen /></RequireAuth>} />
        <Route path="/results" element={<RequireAuth><ExamResultsReview /></RequireAuth>} />
        <Route path="/timeline" element={<RequireAuth><YearByYearTopicTimeline /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </BrowserRouter>
    </AuthProvider>
  );
}
