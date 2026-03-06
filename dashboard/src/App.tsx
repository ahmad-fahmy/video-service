import React, { useState } from 'react';
import Sidebar from './components/Sidebar';
import Transcoder from './components/Transcoder';
import SocialAccounts from './components/SocialAccounts';
import ScrapingHistory from './components/ScrapingHistory';
import { Menu } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const App = () => {
    const [currentView, setView] = useState('transcoder');
    const [sidebarOpen, setSidebarOpen] = useState(false);

    const renderView = () => {
        switch (currentView) {
            case 'transcoder':
                return <Transcoder />;
            case 'social-accounts':
                return <SocialAccounts />;
            case 'scraping-history':
                return <ScrapingHistory />;
            default:
                return <Transcoder />;
        }
    };

    return (
        <div className="min-h-screen bg-[#f8fafc] text-slate-900 font-sans">
            <Sidebar
                currentView={currentView}
                setView={setView}
                isOpen={sidebarOpen}
                setIsOpen={setSidebarOpen}
            />

            <div className="lg:ml-[280px] min-h-screen flex flex-col">
                {/* Top Navbar */}
                <header className="sticky top-0 z-30 lg:hidden bg-white/80 backdrop-blur-md border-b border-slate-200 px-6 py-4 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
                            <span className="text-white font-bold text-sm">E</span>
                        </div>
                        <h1 className="text-lg font-bold tracking-tight text-slate-900">Eka Portal</h1>
                    </div>
                    <button
                        onClick={() => setSidebarOpen(true)}
                        className="p-2 text-slate-500 hover:text-slate-900 transition-colors"
                    >
                        <Menu size={24} />
                    </button>
                </header>

                <main className="flex-1 p-6 md:p-10 lg:p-12 max-w-7xl w-full mx-auto">
                    <AnimatePresence mode="wait">
                        <motion.div
                            key={currentView}
                            initial={{ opacity: 0, y: 10 }}
                            animate={{ opacity: 1, y: 0 }}
                            exit={{ opacity: 0, y: -10 }}
                            transition={{ duration: 0.2, ease: 'easeOut' }}
                        >
                            {renderView()}
                        </motion.div>
                    </AnimatePresence>
                </main>

                <footer className="py-8 px-10 border-t border-slate-100 text-center">
                    <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">
                        Internal Administration &bull; Pipeline v2.4
                    </p>
                </footer>
            </div>
        </div>
    );
};

export default App;
