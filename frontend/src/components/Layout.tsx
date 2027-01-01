import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';

export default function Layout() {
  return (
    <div className="flex flex-col md:flex-row min-h-screen md:h-screen">
      <Sidebar />
      <main className="flex-1 min-w-0 md:overflow-y-auto p-5 sm:p-8 bg-page">
        <Outlet />
      </main>
    </div>
  );
}
