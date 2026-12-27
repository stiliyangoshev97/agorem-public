/** App root: providers + router + toaster. */
import { RouterProvider } from 'react-router-dom';
import { Toaster } from 'sonner';
import { QueryProvider } from '@/providers';
import { router } from '@/router';

export function App() {
  return (
    <QueryProvider>
      <RouterProvider router={router} />
      <Toaster position="bottom-right" toastOptions={{ className: 'font-sans' }} />
    </QueryProvider>
  );
}
