import React from 'react';

const StatCard = ({ title, value, icon, color, trend }: any) => {
    const colors: any = {
        primary: 'text-blue-600 bg-blue-50 border-blue-100',
        success: 'text-emerald-600 bg-emerald-50 border-emerald-100',
        error: 'text-rose-600 bg-rose-50 border-rose-100',
        warning: 'text-amber-600 bg-amber-50 border-amber-100',
        slate: 'text-slate-600 bg-slate-50 border-slate-100'
    };

    return (
        <div className="card group hover:shadow-md transition-all duration-300 border-slate-200">
            <div className="flex items-start justify-between mb-4">
                <div className={`p-3 rounded-2xl border ${colors[color]} group-hover:scale-110 transition-transform duration-300 shadow-sm`}>
                    {icon}
                </div>
                {trend && (
                    <div className="flex items-center gap-1 text-[10px] font-bold text-emerald-600 bg-emerald-50 px-2 py-1 rounded-full border border-emerald-100">
                        {trend}
                    </div>
                )}
            </div>
            <div className="flex flex-col">
                <span className="text-[10px] uppercase tracking-[0.1em] font-bold text-slate-500 mb-1">{title}</span>
                <span className="text-3xl font-bold text-slate-900 tracking-tight leading-none">{value}</span>
            </div>
        </div>
    );
};

export default StatCard;
