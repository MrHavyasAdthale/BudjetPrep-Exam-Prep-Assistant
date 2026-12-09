import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from './AuthProvider';

/** Sends signed-out visitors to /login and brings them back after signing in. */
export default function RequireAuth({ children }) {
  const { loading, session, configured } = useAuth();
  const location = useLocation();

  if (!configured) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-warm-parchment p-gutter-lg">
        <p role="alert" className="max-w-md rounded-lg bg-light-secondary-container border border-muted-copper p-4 font-body text-body-md text-light-on-secondary-container">
          Sign-in is not set up yet: the site needs VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY.
        </p>
      </div>
    );
  }
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-warm-parchment">
        <p className="font-body text-body-lg text-light-on-surface-variant" role="status">Checking your sign-in…</p>
      </div>
    );
  }
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return children;
}
