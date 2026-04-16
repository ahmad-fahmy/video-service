import React, { useEffect, useState, useCallback } from 'react';
import axios from 'axios';
import {
    Plus,
    Instagram,
    Youtube,
    MoreVertical,
    Play,
    Edit2,
    Trash2,
    ExternalLink,
    AlertCircle,
    CheckCircle2,
    Clock,
    X,
    Info,
    Globe,
    ChevronLeft,
    ChevronRight
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

interface SocialAccount {
    id: number;
    platform: string;
    account_url: string;
    account_handle: string;
    max_videos: number;
    scrape_interval_hours: number;
    last_scraped_at: string | null;
}

interface PaginationMeta {
    total: number;
    page: number;
    perPage: number;
    maxPage: number;
}

const SocialAccounts = () => {
    const [accounts, setAccounts] = useState<SocialAccount[]>([]);
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);
    const [editingAccount, setEditingAccount] = useState<SocialAccount | null>(null);
    const [scrapingId, setScrapingId] = useState<number | null>(null);
    const [page, setPage] = useState(1);
    const [meta, setMeta] = useState<PaginationMeta>({ total: 0, page: 1, perPage: 10, maxPage: 1 });

    const [form, setForm] = useState({
        platform: 'instagram',
        account_handle: '',
        account_url: '',
        max_videos: 10,
        scrape_interval_hours: 24,
    });

    const fetchAccounts = useCallback(async () => {
        setLoading(true);
        try {
            const response = await axios.get('/api/social-accounts', {
                params: { page, perPage: 9 }
            });
            setAccounts(response.data.data || []);
            setMeta(response.data.meta.pagination || { total: 0, page: 1, perPage: 9, maxPage: 1 });
        } catch (error) {
            console.error('Failed to fetch accounts:', error);
        } finally {
            setLoading(false);
        }
    }, [page]);

    useEffect(() => {
        fetchAccounts();
    }, [fetchAccounts]);

    const handleSave = async () => {
        try {
            if (editingAccount) {
                await axios.put(`/api/social-accounts/${editingAccount.id}`, form);
            } else {
                await axios.post('/api/social-accounts', form);
            }
            setModalOpen(false);
            fetchAccounts();
        } catch (error) {
            console.error('Save failed:', error);
            alert('Failed to save account details.');
        }
    };

    const handleDelete = async (id: number) => {
        if (!confirm('Permanent delete? This cannot be undone.')) return;
        try {
            await axios.delete(`/api/social-accounts/${id}`);
            fetchAccounts();
        } catch (error) {
            console.error('Delete failed:', error);
        }
    };

    const handleScrapeNow = async (id: number) => {
        setScrapingId(id);
        try {
            // Setting last_scraped_at to epoch to force immediate refresh in next pending check
            await axios.put(`/api/social-accounts/${id}`, { last_scraped_at: '1970-01-01T00:00:00Z' });
            setTimeout(() => setScrapingId(null), 2000);
            fetchAccounts();
        } catch (error) {
            console.error('Scrape trigger failed:', error);
            setScrapingId(null);
        }
    };

    const openModal = (account: SocialAccount | null = null) => {
        if (account) {
            setEditingAccount(account);
            setForm({
                platform: account.platform,
                account_handle: account.account_handle,
                account_url: account.account_url,
                max_videos: account.max_videos,
                scrape_interval_hours: account.scrape_interval_hours,
            });
        } else {
            setEditingAccount(null);
            setForm({
                platform: 'instagram',
                account_handle: '',
                account_url: '',
                max_videos: 10,
                scrape_interval_hours: 24,
            });
        }
        setModalOpen(true);
    };

    const getPlatformIcon = (platform: string) => {
        switch (platform.toLowerCase()) {
            case 'instagram': return <Instagram size={18} className="text-pink-500" />;
            case 'youtube': return <Youtube size={18} className="text-rose-500" />;
            default: return <Globe size={18} className="text-slate-400" />;
        }
    };

    return (
        <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-10"
        >
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
                <div>
                    <h2 className="text-4xl font-bold text-slate-900 tracking-tight">Social Accounts</h2>
                    <p className="text-slate-500 text-sm mt-2 font-medium">Inventory of managed content sources</p>
                </div>
                <button
                    onClick={() => openModal()}
                    className="flex items-center gap-2 px-6 py-3 bg-blue-600 text-white rounded-2xl font-bold text-sm shadow-lg shadow-blue-600/20 hover:scale-[1.02] transition-all active:scale-[0.98]"
                >
                    <Plus size={18} /> Register Account
                </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
                <AnimatePresence mode="popLayout">
                    {accounts.map((account) => (
                        <motion.div
                            layout
                            key={account.id}
                            initial={{ opacity: 0, scale: 0.98 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.98 }}
                            className="bg-white rounded-[2rem] p-6 border border-slate-200 shadow-sm hover:shadow-md transition-all group"
                        >
                            <div className="flex items-start justify-between mb-8">
                                <div className="p-4 rounded-2xl bg-slate-50 border border-slate-100 group-hover:bg-white group-hover:border-blue-100 transition-colors">
                                    {getPlatformIcon(account.platform)}
                                </div>
                                <div className="flex items-center gap-1">
                                    <button
                                        onClick={() => openModal(account)}
                                        className="p-2 text-slate-400 hover:text-blue-600 transition-colors hover:bg-blue-50 rounded-xl"
                                    >
                                        <Edit2 size={14} />
                                    </button>
                                    <button
                                        onClick={() => handleDelete(account.id)}
                                        className="p-2 text-slate-400 hover:text-red-600 transition-colors hover:bg-red-50 rounded-xl"
                                    >
                                        <Trash2 size={14} />
                                    </button>
                                </div>
                            </div>

                            <div className="space-y-6">
                                <div>
                                    <h3 className="text-xl font-bold text-slate-900 tracking-tight leading-none mb-1.5">
                                        {account.account_handle}
                                    </h3>
                                    <a
                                        href={account.account_url}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="text-[10px] text-blue-600 font-bold uppercase tracking-widest flex items-center gap-1.5 hover:underline"
                                    >
                                        Source Link <ExternalLink size={10} />
                                    </a>
                                </div>

                                <div className="grid grid-cols-2 gap-4">
                                    <div className="p-4 rounded-2xl bg-slate-50/50 border border-slate-100">
                                        <span className="text-[10px] text-slate-400 block uppercase font-bold tracking-widest mb-1.5">Capacity</span>
                                        <span className="text-sm font-bold text-slate-700">{account.max_videos} vids</span>
                                    </div>
                                    <div className="p-4 rounded-2xl bg-slate-50/50 border border-slate-100">
                                        <span className="text-[10px] text-slate-400 block uppercase font-bold tracking-widest mb-1.5">Frequency</span>
                                        <span className="text-sm font-bold text-slate-700">{account.scrape_interval_hours}h</span>
                                    </div>
                                </div>

                                <div className="pt-2 flex items-center justify-between gap-4">
                                    <div className="flex-1 min-w-0">
                                        <div className="flex items-center gap-1.5 text-slate-400 font-medium font-sans">
                                            <Clock size={12} />
                                            <span className="text-[10px] uppercase tracking-widest truncate">
                                                {account.last_scraped_at ? `Last: ${new Date(account.last_scraped_at).toLocaleDateString()}` : 'No history'}
                                            </span>
                                        </div>
                                    </div>
                                    <button
                                        onClick={() => handleScrapeNow(account.id)}
                                        disabled={scrapingId === account.id}
                                        className={`flex items-center gap-2 px-4 py-2 rounded-xl text-[10px] font-bold uppercase tracking-widest transition-all ${scrapingId === account.id
                                            ? 'bg-blue-600 text-white shadow-md shadow-blue-600/20'
                                            : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
                                            }`}
                                    >
                                        <Play size={10} fill={scrapingId === account.id ? "currentColor" : "none"} />
                                        {scrapingId === account.id ? 'Reset' : 'Queue'}
                                    </button>
                                </div>
                            </div>
                        </motion.div>
                    ))}
                </AnimatePresence>

                {accounts.length === 0 && !loading && (
                    <div className="col-span-full py-32 flex flex-col items-center justify-center text-slate-400 gap-4">
                        <Instagram size={48} className="opacity-20 translate-y-2" />
                        <div className="text-center">
                            <p className="text-sm font-bold text-slate-600">No active sources tracked</p>
                            <button onClick={() => openModal()} className="mt-2 text-xs font-bold text-blue-600 hover:underline">Register your first account</button>
                        </div>
                    </div>
                )}
            </div>

            {/* Pagination */}
            {meta.maxPage > 1 && (
                <div className="flex items-center justify-between mt-6 px-4">
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">
                        Total {meta.total} records
                    </span>
                    <div className="flex items-center gap-2">
                        <button
                            disabled={page <= 1 || loading}
                            onClick={() => setPage(p => Math.max(1, p - 1))}
                            className="p-2 rounded-xl border border-slate-200 hover:bg-white text-slate-400 hover:text-slate-900 transition-colors disabled:opacity-30"
                        >
                            <ChevronLeft size={16} />
                        </button>
                        <div className="flex items-center gap-1.5 mx-2">
                            {[...Array(meta.maxPage)].map((_, i) => {
                                const p = i + 1;
                                return (
                                    <button
                                        key={p}
                                        onClick={() => setPage(p)}
                                        className={`w-8 h-8 rounded-xl text-[10px] font-bold transition-all ${page === p
                                            ? 'bg-blue-600 text-white shadow-md shadow-blue-600/20'
                                            : 'text-slate-400 hover:bg-white hover:text-slate-900'
                                            }`}
                                    >
                                        {p}
                                    </button>
                                );
                            })}
                        </div>
                        <button
                            disabled={page >= meta.maxPage || loading}
                            onClick={() => setPage(p => Math.min(meta.maxPage, p + 1))}
                            className="p-2 rounded-xl border border-slate-200 hover:bg-white text-slate-400 hover:text-slate-900 transition-colors disabled:opacity-30"
                        >
                            <ChevronRight size={16} />
                        </button>
                    </div>
                </div>
            )}

            {/* Integration Details card */}
            <div className="bg-white/50 backdrop-blur-sm rounded-[2rem] p-10 border border-slate-200 relative overflow-hidden">
                <div className="absolute top-0 right-0 w-64 h-64 bg-blue-600/5 blur-[100px] rounded-full -mr-20 -mt-20" />
                <div className="relative z-10 grid grid-cols-1 lg:grid-cols-2 gap-10">
                    <div>
                        <div className="flex items-center gap-4 mb-6">
                            <div className="p-3.5 rounded-2xl bg-blue-50 text-blue-600 border border-blue-100">
                                <Info size={24} />
                            </div>
                            <h3 className="text-2xl font-bold text-slate-900 tracking-tight">n8n Execution Mesh</h3>
                        </div>
                        <p className="text-slate-500 text-sm leading-relaxed max-w-lg">
                            The scraping logic is decoupled via an external workflow engine. These endpoints enable the n8n orchestrator to manage account prioritization and content ingestion.
                        </p>
                    </div>
                    <div className="space-y-4 font-mono">
                        {[
                            { method: 'GET', path: '/api/social-accounts/pending', desc: 'Sync pending' },
                            { method: 'POST', path: '/api/scraping-runs', desc: 'Log start' },
                            { method: 'PATCH', path: '/api/scraping-runs/:id', desc: 'Finalize metrics' }
                        ].map((ep, i) => (
                            <div key={i} className="flex items-center gap-4 group p-3 rounded-2xl bg-white border border-slate-100 hover:border-blue-100 transition-all font-sans">
                                <span className={`min-w-14 text-center py-1 rounded text-[10px] font-bold uppercase tracking-wider ${ep.method === 'GET' ? 'bg-emerald-50 text-emerald-600' :
                                    ep.method === 'POST' ? 'bg-blue-50 text-blue-600' : 'bg-amber-50 text-amber-600'
                                    }`}>
                                    {ep.method}
                                </span>
                                <span className="text-xs font-mono font-bold text-slate-600 flex-1">{ep.path}</span>
                                <span className="text-[10px] font-bold text-slate-300 uppercase italic opacity-0 group-hover:opacity-100 transition-all">{ep.desc}</span>
                            </div>
                        ))}
                    </div>
                </div>
            </div>

            {/* Modal */}
            <AnimatePresence>
                {modalOpen && (
                    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4">
                        <motion.div
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            exit={{ opacity: 0 }}
                            onClick={() => setModalOpen(false)}
                            className="fixed inset-0 bg-slate-900/40 backdrop-blur-md"
                        />
                        <motion.div
                            initial={{ opacity: 0, scale: 0.98, y: 10 }}
                            animate={{ opacity: 1, scale: 1, y: 0 }}
                            exit={{ opacity: 0, scale: 0.98, y: 10 }}
                            className="bg-white w-full max-w-md rounded-[2.5rem] shadow-2xl relative z-10 overflow-hidden border border-slate-200"
                        >
                            <div className="p-10">
                                <div className="flex items-center justify-between mb-10">
                                    <h3 className="text-2xl font-bold text-slate-900 tracking-tight">
                                        {editingAccount ? 'Update Profile' : 'New Source'}
                                    </h3>
                                    <button onClick={() => setModalOpen(false)} className="p-2 text-slate-400 hover:text-slate-900 transition-colors bg-slate-50 rounded-xl">
                                        <X size={20} />
                                    </button>
                                </div>

                                <div className="space-y-6">
                                    <div className="space-y-2.5">
                                        <label className="text-[10px] uppercase font-bold tracking-widest text-slate-400 ml-1">Platform Protocol</label>
                                        <div className="flex gap-2">
                                            {['instagram', 'youtube'].map((p) => (
                                                <button
                                                    key={p}
                                                    onClick={() => setForm({ ...form, platform: p })}
                                                    className={`flex-1 py-3 rounded-2xl border text-[11px] font-bold capitalize transition-all ${form.platform === p
                                                        ? 'bg-blue-50 border-blue-600 text-blue-600'
                                                        : 'bg-slate-50 border-slate-100 text-slate-400 hover:bg-white hover:border-slate-200 italic font-mono underline'
                                                        }`}
                                                >
                                                    {p}
                                                </button>
                                            ))}
                                        </div>
                                    </div>

                                    <div className="space-y-2.5">
                                        <label className="text-[10px] uppercase font-bold tracking-widest text-slate-400 ml-1">Account Handle</label>
                                        <input
                                            type="text"
                                            value={form.account_handle}
                                            onChange={(e) => setForm({ ...form, account_handle: e.target.value })}
                                            placeholder="@handle"
                                            className="w-full bg-slate-50 border-2 border-slate-100 rounded-2xl p-4 text-sm font-bold text-slate-900 focus:outline-none focus:ring-4 focus:ring-blue-600/5 focus:border-blue-600/30 transition-all placeholder:text-slate-300 placeholder:italic"
                                        />
                                    </div>

                                    <div className="space-y-2.5">
                                        <label className="text-[10px] uppercase font-bold tracking-widest text-slate-400 ml-1">Direct URI Link</label>
                                        <input
                                            type="text"
                                            value={form.account_url}
                                            onChange={(e) => setForm({ ...form, account_url: e.target.value })}
                                            placeholder="https://..."
                                            className="w-full bg-slate-50 border-2 border-slate-100 rounded-2xl p-4 text-sm font-bold text-slate-900 focus:outline-none focus:ring-4 focus:ring-blue-600/5 focus:border-blue-600/30 transition-all placeholder:text-slate-300"
                                        />
                                    </div>

                                    <div className="grid grid-cols-2 gap-4">
                                        <div className="space-y-2.5">
                                            <label className="text-[10px] uppercase font-bold tracking-widest text-slate-400 ml-1">Batch Limit</label>
                                            <input
                                                type="number"
                                                value={form.max_videos}
                                                onChange={(e) => setForm({ ...form, max_videos: parseInt(e.target.value) })}
                                                className="w-full bg-slate-50 border-2 border-slate-100 rounded-2xl p-4 text-sm font-bold text-slate-900 focus:outline-none"
                                            />
                                        </div>
                                        <div className="space-y-2.5">
                                            <label className="text-[10px] uppercase font-bold tracking-widest text-slate-400 ml-1">Interval (h)</label>
                                            <input
                                                type="number"
                                                value={form.scrape_interval_hours}
                                                onChange={(e) => setForm({ ...form, scrape_interval_hours: parseInt(e.target.value) })}
                                                className="w-full bg-slate-50 border-2 border-slate-100 rounded-2xl p-4 text-sm font-bold text-slate-900 focus:outline-none"
                                            />
                                        </div>
                                    </div>
                                </div>

                                <div className="mt-12 flex gap-4">
                                    <button
                                        onClick={() => setModalOpen(false)}
                                        className="flex-1 py-4 rounded-2xl text-[11px] font-bold text-slate-400 hover:bg-slate-50 transition-all uppercase tracking-widest italic"
                                    >
                                        Cancel
                                    </button>
                                    <button
                                        onClick={handleSave}
                                        className="flex-[2] py-4 rounded-2xl bg-blue-600 text-white text-[11px] font-bold shadow-lg shadow-blue-600/20 hover:scale-[1.02] transition-all uppercase tracking-widest flex items-center justify-center gap-2"
                                    >
                                        Finalize Connection <CheckCircle2 size={16} />
                                    </button>
                                </div>
                            </div>
                        </motion.div>
                    </div>
                )}
            </AnimatePresence>
        </motion.div>
    );
};

export default SocialAccounts;
