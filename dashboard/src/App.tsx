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
    LayoutDashboard,
    Server,
    AlertCircle,
    Search,
    X
} from 'lucide-react';

interface TranscodingJob {
    id: number;
    videoId: number;
    videoCode: string;
    videoUrl: string;
    status: 'PENDING' | 'PROCESSING' | 'SUCCESS' | 'FAILED';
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

const App = () => {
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

    // Debounce search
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
                    <span className="badge border-success/30 bg-success/10 text-success">
                        <CheckCircle size={12} /> Success
                    </span>
                );
            case 'FAILED':
                return (
                    <span className="badge border-error/30 bg-error/10 text-error">
                        <XCircle size={12} /> Failed
                    </span>
                );
            case 'PROCESSING':
                return (
                    <span className="badge border-primary/30 bg-primary/10 text-primary">
                        <Activity size={12} className="animate-pulse" /> Processing
                    </span>
                );
            default:
                return (
                    <span className="badge border-warning/30 bg-warning/10 text-warning">
                        <Clock size={12} /> Pending
                    </span>
                );
        }
    };

    return (
        <div className="min-h-screen bg-slate-50">
            {/* Header */}
            <header className="sticky top-0 z-50 bg-white/80 backdrop-blur-md border-b border-slate-200">
                <div className="max-w-7xl mx-auto px-6 py-3 flex justify-between items-center">
                    <div className="flex items-center gap-3">
                        <div className="p-2 bg-primary rounded-lg shadow-sm shadow-primary/30 text-white">
                            <LayoutDashboard size={18} />
                        </div>
                        <h1 className="text-lg font-bold text-slate-900 tracking-tight">
                            Eka Portal <span className="text-slate-400 font-medium mx-1">/</span> <span className="text-primary text-sm uppercase tracking-wider">Transcoder</span>
                        </h1>
                    </div>

                    <div className="flex items-center gap-4 text-xs text-slate-500">
                        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-100 border border-slate-200">
                            <div className="w-1.5 h-1.5 rounded-full bg-success animate-pulse" />
                            <span className="font-medium">Backend: Connected</span>
                        </div>
                        <button onClick={() => fetchJobs()} className="p-1.5 hover:bg-slate-100 rounded-lg transition-colors text-slate-400">
                            <RefreshCcw size={16} className={loading && !jobs.length ? 'animate-spin' : ''} />
                        </button>
                    </div>
                </div>
            </header>

            <main className="max-w-7xl mx-auto px-6 py-8 space-y-6">
                {/* Compact Statistics Deck */}
                <section className="grid grid-cols-1 md:grid-cols-4 gap-4">
                    <StatCard title="Total Jobs" value={meta.total} icon={<ChevronRight size={16} />} color="slate" />
                    <StatCard title="Successful" value={jobs.filter(j => j.status === 'SUCCESS').length} icon={<CheckCircle size={16} />} color="success" />
                    <StatCard title="Failures" value={jobs.filter(j => j.status === 'FAILED').length} icon={<AlertCircle size={16} />} color="error" />
                    <StatCard title="Processing" value={jobs.filter(j => j.status === 'PROCESSING' || j.status === 'PENDING').length} icon={<Activity size={16} />} color="primary" />
                </section>

                {/* Compact Job List */}
                <section className="card bg-white !p-0 shadow-sm border-slate-200 overflow-hidden">
                    <div className="p-4 border-b border-slate-100 bg-slate-50/50 flex flex-col md:flex-row md:items-center justify-between gap-4">
                        <h2 className="text-md font-bold text-slate-900">Transcoding Pipeline</h2>

                        {/* Compact Search Bar */}
                        <div className="relative group max-w-sm w-full">
                            <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                                <Search size={14} className="text-slate-400" />
                            </div>
                            <input
                                type="text"
                                placeholder="Search code..."
                                value={searchInput}
                                onChange={(e) => setSearchInput(e.target.value)}
                                className="w-full bg-white border border-slate-200 rounded-lg py-1.5 pl-9 pr-8 text-sm focus:outline-none focus:ring-2 focus:ring-primary/10 focus:border-primary/30 transition-all"
                            />
                            {searchInput && (
                                <button
                                    onClick={() => setSearchInput('')}
                                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-900"
                                >
                                    <X size={12} />
                                </button>
                            )}
                        </div>
                    </div>

                    <div className="overflow-x-auto min-h-[300px]">
                        <table className="w-full">
                            <thead>
                                <tr className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-100 bg-slate-50/30">
                                    <th className="px-6 py-3 text-left">Code</th>
                                    <th className="px-6 py-3 text-left">Status</th>
                                    <th className="px-6 py-3 text-left">Time</th>
                                    <th className="px-6 py-3 text-left">Created</th>
                                    <th className="px-6 py-3 text-right">Action</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100 text-sm">
                                {jobs.map((job) => (
                                    <tr key={job.id} className="hover:bg-slate-50/80 transition-colors group">
                                        <td className="px-6 py-3">
                                            <div className="flex flex-col">
                                                <span className="font-bold text-slate-700">{job.videoCode}</span>
                                                <a href={job.videoUrl} target="_blank" rel="noreferrer" className="text-[10px] text-primary hover:underline flex items-center gap-1">
                                                    Source <ExternalLink size={8} />
                                                </a>
                                            </div>
                                        </td>
                                        <td className="px-6 py-3">
                                            <div className="space-y-1">
                                                {getStatusBadge(job.status)}
                                                {job.errorMsg && (
                                                    <div className="text-[9px] text-red-500 leading-tight italic max-w-[180px]">
                                                        {job.errorMsg.substring(0, 50)}...
                                                    </div>
                                                )}
                                            </div>
                                        </td>
                                        <td className="px-6 py-3">
                                            <span className="text-slate-600 font-medium">{job.duration ? `${job.duration}s` : '--'}</span>
                                        </td>
                                        <td className="px-6 py-3">
                                            <div className="text-[10px] leading-tight flex flex-col">
                                                <span className="text-slate-500">{new Date(job.createdAt).toLocaleDateString()}</span>
                                                <span className="text-slate-400">{new Date(job.createdAt).toLocaleTimeString()}</span>
                                            </div>
                                        </td>
                                        <td className="px-6 py-3 text-right">
                                            {job.status === 'FAILED' && (
                                                <button
                                                    onClick={() => handleRetry(job.id)}
                                                    disabled={isRetrying === job.id}
                                                    className="p-1.5 rounded-lg border border-slate-200 hover:border-primary/40 hover:bg-primary/5 text-slate-400 hover:text-primary transition-all disabled:opacity-30"
                                                    title="Retry"
                                                >
                                                    <RefreshCcw size={14} className={isRetrying === job.id ? 'animate-spin' : ''} />
                                                </button>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                                {jobs.length === 0 && !loading && (
                                    <tr>
                                        <td colSpan={5} className="px-6 py-16 text-center">
                                            <p className="text-xs text-slate-400">No matching jobs found.</p>
                                        </td>
                                    </tr>
                                )}
                            </tbody>
                        </table>
                    </div>

                    {/* Compact Pagination */}
                    <div className="p-3 px-6 border-t border-slate-100 bg-slate-50/50 flex items-center justify-between">
                        <span className="text-[10px] text-slate-400">
                            {meta.total} total items
                        </span>

                        <div className="flex items-center gap-1">
                            <button
                                disabled={page <= 1 || loading}
                                onClick={() => setPage(p => Math.max(1, p - 1))}
                                className="p-1.5 rounded-md border border-slate-200 hover:bg-white text-slate-500 disabled:opacity-30"
                            >
                                <ChevronLeft size={14} />
                            </button>

                            <div className="flex items-center gap-1 mx-1">
                                {[...Array(meta.last_page)].map((_, i) => {
                                    const p = i + 1;
                                    if (meta.last_page > 3 && Math.abs(p - page) > 1 && p !== 1 && p !== meta.last_page) {
                                        if (p === 2 || p === meta.last_page - 1) return <span key={p} className="text-slate-300 text-[10px]">..</span>;
                                        return null;
                                    }
                                    return (
                                        <button
                                            key={p}
                                            onClick={() => setPage(p)}
                                            className={`w-6 h-6 rounded-md text-[10px] font-bold ${page === p
                                                    ? 'bg-primary text-white'
                                                    : 'hover:bg-white text-slate-400'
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
                                className="p-1.5 rounded-md border border-slate-200 hover:bg-white text-slate-500 disabled:opacity-30"
                            >
                                <ChevronRight size={14} />
                            </button>
                        </div>
                    </div>
                </section>
            </main>
        </div>
    );
};

const StatCard = ({ title, value, icon, color }: any) => {
    const colors: any = {
        primary: 'text-primary bg-primary/5 border-primary/10',
        success: 'text-green-600 bg-green-50 border-green-100',
        error: 'text-red-600 bg-red-50 border-red-100',
        slate: 'text-slate-600 bg-slate-50 border-slate-100'
    };

    return (
        <div className="card flex items-center gap-4 bg-white">
            <div className={`p-2.5 rounded-lg border ${colors[color]}`}>
                {icon}
            </div>
            <div className="flex flex-col">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-slate-400">{title}</span>
                <span className="text-xl font-bold text-slate-900">{value}</span>
            </div>
        </div>
    );
};

export default App;
