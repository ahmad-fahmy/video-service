import React, { useEffect, useState, useCallback } from 'react';
import axios from 'axios';
import {
    History,
    CheckCircle2,
    XCircle,
    Clock,
    AlertTriangle,
    ChevronDown,
    ChevronUp,
    Instagram,
    Youtube,
    Globe,
    Terminal,
    ChevronLeft,
    ChevronRight
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import StatCard from './StatCard';

interface ScrapingRun {
    id: number;
    social_account_id: number;
    platform: string;
    status: string;
    videos_found: number;
    videos_new: number;
    videos_skipped: number;
    videos_failed: number;
    error_log: string | null;
    created_at: string;
}

interface PaginationMeta {
    total: number;
    page: number;
    perPage: number;
    maxPage: number;
}

const ScrapingHistory = () => {
    const [runs, setRuns] = useState<ScrapingRun[]>([]);
    const [loading, setLoading] = useState(true);
    const [expandedId, setExpandedId] = useState<number | null>(null);
    const [page, setPage] = useState(1);
    const [meta, setMeta] = useState<PaginationMeta>({ total: 0, page: 1, perPage: 10, maxPage: 1 });

    const fetchRuns = useCallback(async () => {
        setLoading(true);
        try {
            const response = await axios.get('/api/scraping-runs', {
                params: { page, perPage: 10 }
            });
            setRuns(response.data.data || []);
            setMeta(response.data.meta.pagination || { total: 0, page: 1, perPage: 10, maxPage: 1 });
        } catch (error) {
            console.error('Failed to fetch runs:', error);
        } finally {
            setLoading(false);
        }
    }, [page]);

    useEffect(() => {
        fetchRuns();
    }, [fetchRuns]);

    const totals = {
        found: runs.reduce((s, r) => s + (r.videos_found || 0), 0),
        new: runs.reduce((s, r) => s + (r.videos_new || 0), 0),
        failed: runs.reduce((s, r) => s + (r.videos_failed || 0), 0),
        sessions: runs.length
    };

    const getStatusIcon = (status: string) => {
        switch (status) {
            case 'completed': return <CheckCircle2 size={14} className="text-emerald-500" />;
            case 'failed': return <XCircle size={14} className="text-rose-500" />;
            case 'running': return <Clock size={14} className="text-blue-500 animate-pulse" />;
            case 'partial': return <AlertTriangle size={14} className="text-amber-500" />;
            default: return <Globe size={14} className="text-slate-400" />;
        }
    };

    const getPlatformIcon = (platform: string) => {
        switch (platform.toLowerCase()) {
            case 'instagram': return <Instagram size={14} className="text-pink-500" />;
            case 'youtube': return <Youtube size={14} className="text-rose-500" />;
            default: return <Globe size={14} className="text-slate-400" />;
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
                    <h2 className="text-4xl font-bold text-slate-900 tracking-tight">Scraping History</h2>
                    <p className="text-slate-500 text-sm mt-2 font-medium">Session logs and platform synchronization metrics</p>
                </div>
            </div>

            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
                <StatCard title="Content Found" value={totals.found} icon={<Globe size={20} />} color="slate" />
                <StatCard title="New Ingested" value={totals.new} icon={<CheckCircle2 size={20} />} color="success" />
                <StatCard title="Failures" value={totals.failed} icon={<AlertTriangle size={20} />} color="error" />
                <StatCard title="Total Sessions" value={totals.sessions} icon={<History size={20} />} color="primary" />
            </section>

            <div className="bg-white rounded-[2rem] border border-slate-200 shadow-sm overflow-hidden">
                <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                        <thead>
                            <tr className="text-[10px] font-bold text-slate-400 uppercase tracking-widest border-b border-slate-100 bg-slate-50/50">
                                <th className="px-8 py-5">Source Platform</th>
                                <th className="px-8 py-5">Status</th>
                                <th className="px-8 py-5 text-center">Metrics (F/N/E)</th>
                                <th className="px-8 py-5">Timestamp</th>
                                <th className="px-8 py-5 text-right">Review</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 font-medium">
                            <AnimatePresence mode="popLayout">
                                {runs.map((run) => (
                                    <React.Fragment key={run.id}>
                                        <motion.tr
                                            layout
                                            initial={{ opacity: 0 }}
                                            animate={{ opacity: 1 }}
                                            className="group hover:bg-slate-50/80 transition-colors"
                                        >
                                            <td className="px-8 py-5">
                                                <div className="flex items-center gap-3">
                                                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 group-hover:bg-white group-hover:border-blue-100 transition-all">
                                                        {getPlatformIcon(run.platform)}
                                                    </div>
                                                    <span className="text-sm font-bold text-slate-900 capitalize tracking-tight">
                                                        {run.platform}
                                                    </span>
                                                </div>
                                            </td>
                                            <td className="px-8 py-5">
                                                <span className={`badge flex w-fit items-center gap-2 ${run.status === 'completed' ? 'border-emerald-500/20 bg-emerald-50 text-emerald-600' :
                                                    run.status === 'failed' ? 'border-rose-500/20 bg-rose-50 text-rose-600' :
                                                        run.status === 'running' ? 'border-blue-500/20 bg-blue-50 text-blue-600' :
                                                            'border-amber-500/20 bg-amber-50 text-amber-600'
                                                    }`}>
                                                    {getStatusIcon(run.status)}
                                                    <span className="capitalize">{run.status}</span>
                                                </span>
                                            </td>
                                            <td className="px-8 py-5">
                                                <div className="flex items-center justify-center gap-5 text-[10px] font-bold tracking-wider leading-none">
                                                    <div className="text-center group-hover:scale-110 transition-transform">
                                                        <span className="text-slate-400 block mb-1">Found</span>
                                                        <span className="text-slate-900 font-bold">{run.videos_found}</span>
                                                    </div>
                                                    <div className="text-center group-hover:scale-110 transition-transform">
                                                        <span className="text-slate-400 block mb-1">New</span>
                                                        <span className="text-blue-600 font-bold">{run.videos_new}</span>
                                                    </div>
                                                    <div className="text-center group-hover:scale-110 transition-transform">
                                                        <span className="text-slate-400 block mb-1">Err</span>
                                                        <span className="text-rose-500 font-bold">{run.videos_failed}</span>
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="px-8 py-5">
                                                <div className="flex flex-col">
                                                    <span className="text-xs text-slate-900">{new Date(run.created_at).toLocaleDateString()}</span>
                                                    <span className="text-[10px] text-slate-400 font-medium">{new Date(run.created_at).toLocaleTimeString()}</span>
                                                </div>
                                            </td>
                                            <td className="px-8 py-5 text-right">
                                                {run.error_log ? (
                                                    <button
                                                        onClick={() => setExpandedId(expandedId === run.id ? null : run.id)}
                                                        className="p-2.5 bg-white border border-slate-200 rounded-xl text-amber-500 hover:bg-amber-50 hover:border-amber-200 transition-all shadow-sm"
                                                    >
                                                        {expandedId === run.id ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                                                    </button>
                                                ) : (
                                                    <div className="w-10 h-10 flex items-center justify-center text-slate-200">
                                                        <CheckCircle2 size={16} className="opacity-40" />
                                                    </div>
                                                )}
                                            </td>
                                        </motion.tr>
                                        <AnimatePresence>
                                            {expandedId === run.id && run.error_log && (
                                                <motion.tr
                                                    initial={{ opacity: 0, height: 0 }}
                                                    animate={{ opacity: 1, height: 'auto' }}
                                                    exit={{ opacity: 0, height: 0 }}
                                                    className="bg-rose-50/30"
                                                >
                                                    <td colSpan={5} className="px-8 py-8">
                                                        <div className="bg-slate-900 rounded-[2rem] p-8 relative overflow-hidden shadow-xl border-t-4 border-rose-500">
                                                            <div className="flex items-center gap-3 mb-6 text-rose-400 text-sm font-bold uppercase tracking-widest">
                                                                <Terminal size={18} /> System Trace Diagnostics
                                                            </div>
                                                            <pre className="text-xs font-mono text-slate-300 whitespace-pre-wrap leading-relaxed max-h-[400px] overflow-y-auto custom-scrollbar">
                                                                {run.error_log}
                                                            </pre>
                                                            <div className="absolute right-8 bottom-8 text-rose-500/5 pointer-events-none">
                                                                <XCircle size={140} />
                                                            </div>
                                                        </div>
                                                    </td>
                                                </motion.tr>
                                            )}
                                        </AnimatePresence>
                                    </React.Fragment>
                                ))}
                            </AnimatePresence>
                            {runs.length === 0 && !loading && (
                                <tr>
                                    <td colSpan={5} className="px-8 py-32 text-center">
                                        <div className="flex flex-col items-center gap-3 text-slate-400">
                                            <History size={40} className="opacity-20" />
                                            <p className="text-sm font-semibold">No sync history available.</p>
                                        </div>
                                    </td>
                                </tr>
                            )}
                        </tbody>
                    </table>
                </div>

                <div className="p-6 px-10 border-t border-slate-100 bg-slate-50/50 flex items-center justify-between">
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
                                if (meta.maxPage > 3 && Math.abs(p - page) > 1 && p !== 1 && p !== meta.maxPage) {
                                    if (p === 2 || p === meta.maxPage - 1) return <span key={p} className="text-slate-300 px-1">..</span>;
                                    return null;
                                }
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
            </div>
        </motion.div>
    );
};

export default ScrapingHistory;
