import React, { useEffect, useState, useCallback } from 'react';
import axios from 'axios';
import {
    CheckCircle,
    XCircle,
    Clock,
    RefreshCcw,
    ExternalLink,
    Activity,
    ChevronRight,
    ChevronLeft,
    AlertCircle,
    Search,
    X
} from 'lucide-react';
import StatCard from './StatCard';
import { motion, AnimatePresence } from 'framer-motion';

interface TranscodingJob {
    id: number;
    videoId: number;
    videoCode: string;
    videoUrl: string;
    status: 'PENDING' | 'PROCESSING' | 'SUCCESS' | 'FAILED' | 'CALLBACK_FAILED';
    duration: number;
    renderInfo: string;
    errorMsg: string;
    retryCount: number;
    createdAt: string;
}

interface PaginationMeta {
    total: number;
    page: number;
    limit: number;
    last_page: number;
}

const Transcoder = () => {
    const [jobs, setJobs] = useState<TranscodingJob[]>([]);
    const [loading, setLoading] = useState(true);
    const [isRetrying, setIsRetrying] = useState<number | null>(null);
    const [search, setSearch] = useState('');
    const [searchInput, setSearchInput] = useState('');
    const [page, setPage] = useState(1);
    const [meta, setMeta] = useState<PaginationMeta>({ total: 0, page: 1, limit: 10, last_page: 1 });

    const fetchJobs = useCallback(async (isPolling = false) => {
        if (!isPolling) setLoading(true);
        try {
            const response = await axios.get('/api/jobs', {
                params: { page, search, limit: 10 }
            });
            setJobs(response.data.data || []);
            setMeta(response.data.meta || { total: 0, page: 1, limit: 10, last_page: 1 });
        } catch (error) {
            console.error('Failed to fetch jobs:', error);
        } finally {
            if (!isPolling) setLoading(false);
        }
    }, [page, search]);

    useEffect(() => {
        fetchJobs();
        const interval = setInterval(() => fetchJobs(true), 4000);
        return () => clearInterval(interval);
    }, [fetchJobs]);

    useEffect(() => {
        const timer = setTimeout(() => {
            setSearch(searchInput);
            setPage(1);
        }, 500);
        return () => clearTimeout(timer);
    }, [searchInput]);

    const handleRetry = async (id: number) => {
        setIsRetrying(id);
        try {
            await axios.post(`/api/jobs/${id}/retry`);
            await fetchJobs();
        } catch (error) {
            console.error('Retry failed:', error);
        } finally {
            setIsRetrying(null);
        }
    };

    const getStatusBadge = (status: string) => {
        switch (status) {
            case 'SUCCESS':
                return (
                    <span className="badge border-emerald-500/20 bg-emerald-50 text-emerald-600">
                        <CheckCircle size={10} /> Success
                    </span>
                );
            case 'FAILED':
                return (
                    <span className="badge border-rose-500/20 bg-rose-50 text-rose-600">
                        <XCircle size={10} /> Failed
                    </span>
                );
            case 'CALLBACK_FAILED':
                return (
                    <span className="badge border-amber-500/20 bg-amber-50 text-amber-600">
                        <AlertCircle size={10} /> Callback Error
                    </span>
                );
            case 'PROCESSING':
                return (
                    <span className="badge border-blue-500/20 bg-blue-50 text-blue-600">
                        <Activity size={10} className="animate-pulse" /> Processing
                    </span>
                );
            default:
                return (
                    <span className="badge border-amber-500/20 bg-amber-50 text-amber-600">
                        <Clock size={10} /> Pending
                    </span>
                );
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
                    <h2 className="text-4xl font-bold text-slate-900 tracking-tight">Transcoder</h2>
                    <p className="text-slate-500 text-sm mt-2 font-medium">Monitoring real-time video processing sequences</p>
                </div>
                <div className="flex items-center gap-3">
                    <button
                        onClick={() => fetchJobs()}
                        className="p-3 bg-white border border-slate-200 rounded-2xl text-slate-500 hover:bg-slate-50 transition-all shadow-sm"
                        title="Refresh"
                    >
                        <RefreshCcw size={18} className={loading && !jobs.length ? 'animate-spin' : ''} />
                    </button>
                    <div className="relative group min-w-[300px]">
                        <Search size={16} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400 group-focus-within:text-blue-600 transition-colors" />
                        <input
                            type="text"
                            placeholder="Search by code or URL..."
                            value={searchInput}
                            onChange={(e) => setSearchInput(e.target.value)}
                            className="w-full bg-white border border-slate-200 rounded-2xl py-3 pl-11 pr-10 text-sm focus:outline-none focus:ring-4 focus:ring-blue-600/5 focus:border-blue-600/30 transition-all placeholder:text-slate-400 shadow-sm"
                        />
                        {searchInput && (
                            <button onClick={() => setSearchInput('')} className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-900 transition-colors">
                                <X size={14} />
                            </button>
                        )}
                    </div>
                </div>
            </div>

            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
                <StatCard title="Total Volume" value={meta.total} icon={<Activity size={20} />} color="slate" />
                <StatCard title="Successful" value={jobs.filter(j => j.status === 'SUCCESS').length} icon={<CheckCircle size={20} />} color="success" />
                <StatCard title="Failures" value={jobs.filter(j => j.status === 'FAILED').length} icon={<AlertCircle size={20} />} color="error" />
                <StatCard title="In Queue" value={jobs.filter(j => j.status === 'PROCESSING' || j.status === 'PENDING').length} icon={<Clock size={20} />} color="primary" />
            </section>

            <div className="bg-white rounded-[2rem] border border-slate-200 shadow-sm overflow-hidden">
                <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                        <thead>
                            <tr className="text-[10px] font-bold text-slate-400 uppercase tracking-widest border-b border-slate-100 bg-slate-50/50">
                                <th className="px-8 py-5">Reference</th>
                                <th className="px-8 py-5">Status</th>
                                <th className="px-8 py-5 text-center">Runtime</th>
                                <th className="px-8 py-5">Created At</th>
                                <th className="px-8 py-5 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 font-medium">
                            <AnimatePresence mode="popLayout">
                                {jobs.map((job) => (
                                    <motion.tr
                                        layout
                                        key={job.id}
                                        initial={{ opacity: 0 }}
                                        animate={{ opacity: 1 }}
                                        exit={{ opacity: 0 }}
                                        className="group hover:bg-slate-50/80 transition-colors"
                                    >
                                        <td className="px-8 py-5">
                                            <div className="flex flex-col gap-0.5">
                                                <span className="text-sm font-bold text-slate-900">{job.videoCode}</span>
                                                <a href={job.videoUrl} target="_blank" rel="noreferrer" className="text-[10px] text-blue-600 hover:underline flex items-center gap-1 font-bold">
                                                    Source Link <ExternalLink size={10} />
                                                </a>
                                            </div>
                                        </td>
                                        <td className="px-8 py-5">
                                            <div className="space-y-1.5 flex flex-col items-start">
                                                {getStatusBadge(job.status)}
                                                {job.errorMsg && (
                                                    <p className="text-[10px] text-slate-500 italic max-w-[200px] truncate" title={job.errorMsg}>
                                                        {job.errorMsg}
                                                    </p>
                                                )}
                                            </div>
                                        </td>
                                        <td className="px-8 py-5 text-center">
                                            <span className="text-sm text-slate-600 font-bold">{job.duration ? `${job.duration}s` : '--'}</span>
                                        </td>
                                        <td className="px-8 py-5">
                                            <div className="flex flex-col">
                                                <span className="text-xs text-slate-900">{new Date(job.createdAt).toLocaleDateString()}</span>
                                                <span className="text-[10px] text-slate-400 font-medium">{new Date(job.createdAt).toLocaleTimeString()}</span>
                                            </div>
                                        </td>
                                        <td className="px-8 py-5 text-right">
                                            {(job.status === 'FAILED' || job.status === 'CALLBACK_FAILED') && (
                                                <button
                                                    onClick={() => handleRetry(job.id)}
                                                    disabled={isRetrying === job.id}
                                                    className="p-2.5 rounded-xl border border-slate-200 hover:border-blue-200 hover:bg-blue-50 text-slate-400 hover:text-blue-600 transition-all disabled:opacity-30"
                                                >
                                                    <RefreshCcw size={14} className={isRetrying === job.id ? 'animate-spin' : ''} />
                                                </button>
                                            )}
                                        </td>
                                    </motion.tr>
                                ))}
                            </AnimatePresence>
                            {jobs.length === 0 && !loading && (
                                <tr>
                                    <td colSpan={5} className="px-8 py-32 text-center">
                                        <div className="flex flex-col items-center gap-3 text-slate-400">
                                            <Activity size={40} className="opacity-40" />
                                            <p className="text-sm font-semibold">No transcoding jobs found.</p>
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
                            {[...Array(meta.last_page)].map((_, i) => {
                                const p = i + 1;
                                if (meta.last_page > 3 && Math.abs(p - page) > 1 && p !== 1 && p !== meta.last_page) {
                                    if (p === 2 || p === meta.last_page - 1) return <span key={p} className="text-slate-300 px-1">..</span>;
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
                            disabled={page >= meta.last_page || loading}
                            onClick={() => setPage(p => Math.min(meta.last_page, p + 1))}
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

export default Transcoder;
