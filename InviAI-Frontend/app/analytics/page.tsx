// Analytics Page - real performance, risk and allocation metrics for the user's holdings
'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/app/components/ui/Card';
import { getAnalytics, PortfolioAnalytics } from '@/app/lib/api';
import {
  Shield,
  Target,
  PieChart,
  AlertTriangle,
  CheckCircle,
  ArrowUpRight,
  ArrowDownRight,
  RefreshCw,
  Info,
} from 'lucide-react';

const SECTOR_COLORS = ['bg-blue-500', 'bg-green-500', 'bg-yellow-500', 'bg-purple-500', 'bg-pink-500', 'bg-indigo-500', 'bg-teal-500', 'bg-orange-500'];

const formatINR = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;

const ReturnCard: React.FC<{ label: string; value: number | null | undefined; hint?: string }> = ({ label, value, hint }) => {
  const known = value !== null && value !== undefined;
  const up = known && value >= 0;
  return (
    <Card>
      <CardContent className="pt-4 pb-4">
        <p className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-1" title={hint}>{label}</p>
        {known ? (
          <div className="flex items-center gap-1">
            <span className={`text-lg font-bold ${up ? 'text-green-600' : 'text-red-600'}`}>
              {up ? '+' : ''}{value.toFixed(2)}%
            </span>
            {up ? <ArrowUpRight className="w-4 h-4 text-green-600" /> : <ArrowDownRight className="w-4 h-4 text-red-600" />}
          </div>
        ) : (
          <span className="text-lg font-bold text-gray-400">—</span>
        )}
      </CardContent>
    </Card>
  );
};

const MetricRow: React.FC<{ name: string; sub: string; value: string; note?: string; noteClass?: string; valueClass?: string }> = ({
  name, sub, value, note, noteClass = 'text-gray-500', valueClass = 'text-gray-900 dark:text-white',
}) => (
  <div className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-800 rounded-lg">
    <div>
      <p className="font-medium text-gray-900 dark:text-white">{name}</p>
      <p className="text-sm text-gray-500 dark:text-gray-400">{sub}</p>
    </div>
    <div className="text-right">
      <span className={`text-xl font-bold ${valueClass}`}>{value}</span>
      {note && <p className={`text-xs ${noteClass}`}>{note}</p>}
    </div>
  </div>
);

export default function AnalyticsPage() {
  const [data, setData] = useState<PortfolioAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await getAnalytics());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load analytics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto mb-4"></div>
          <p className="text-gray-600 dark:text-gray-400">Analysing one year of price history...</p>
        </div>
      </div>
    );
  }

  const header = (
    <div className="flex items-start justify-between gap-4">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Portfolio Analytics</h1>
        <p className="text-gray-600 dark:text-gray-400 mt-1">
          Performance, risk and allocation of your current holdings, from one year of daily NSE prices
        </p>
      </div>
      <button
        onClick={load}
        className="px-3 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center gap-2"
      >
        <RefreshCw className="w-4 h-4" /> Refresh
      </button>
    </div>
  );

  if (error || !data) {
    return (
      <div className="space-y-6">
        {header}
        <Card><CardContent className="py-10 text-center text-gray-600 dark:text-gray-400">{error}</CardContent></Card>
      </div>
    );
  }

  if (data.holdings_count === 0) {
    return (
      <div className="space-y-6">
        {header}
        <Card><CardContent className="py-10 text-center text-gray-600 dark:text-gray-400">
          Add stocks to a portfolio to see analytics.
        </CardContent></Card>
      </div>
    );
  }

  const { returns, risk } = data;

  return (
    <div className="space-y-6">
      {header}

      {data.is_sample_data && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-yellow-50 dark:bg-yellow-900/20 text-sm text-yellow-800 dark:text-yellow-300">
          <Info className="w-4 h-4" /> Yahoo Finance was unreachable for some stocks, so part of this uses sample prices.
        </div>
      )}

      {/* Returns */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <ReturnCard label="Total return" value={data.total_return} hint="Current value against what you paid" />
        <ReturnCard label="1 day" value={returns?.daily} />
        <ReturnCard label="1 week" value={returns?.weekly} />
        <ReturnCard label="1 month" value={returns?.monthly} />
        <ReturnCard label="Year to date" value={returns?.ytd} />
        <ReturnCard label="1 year" value={returns?.one_year} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Risk Metrics */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="w-5 h-5 text-purple-600" />
              Risk Metrics
            </CardTitle>
          </CardHeader>
          <CardContent>
            {risk ? (
              <div className="space-y-4">
                <MetricRow
                  name="Beta vs NIFTY 50" sub="Sensitivity to the market"
                  value={risk.beta !== null ? risk.beta.toFixed(2) : '—'}
                  note={risk.beta === null ? undefined : Math.abs(risk.beta - 1) < 0.05 ? 'Moves in line with the market' : risk.beta > 1 ? 'Moves more than the market' : 'Moves less than the market'}
                  noteClass={risk.beta !== null && risk.beta >= 1.05 ? 'text-yellow-600' : 'text-green-600'}
                />
                <MetricRow
                  name="Sharpe ratio" sub="Return per unit of risk (risk-free 6.5%)"
                  value={risk.sharpe_ratio !== null ? risk.sharpe_ratio.toFixed(2) : '—'}
                  note={risk.sharpe_ratio === null ? undefined : risk.sharpe_ratio >= 1 ? 'Good' : risk.sharpe_ratio >= 0 ? 'Below 1' : 'Below the risk-free rate'}
                  noteClass={risk.sharpe_ratio !== null && risk.sharpe_ratio >= 1 ? 'text-green-600' : 'text-yellow-600'}
                />
                <MetricRow
                  name="Volatility" sub="Annualised standard deviation"
                  value={`${risk.volatility.toFixed(1)}%`}
                  note={risk.volatility < 15 ? 'Low' : risk.volatility <= 25 ? 'Moderate' : 'High'}
                  noteClass={risk.volatility > 25 ? 'text-red-600' : 'text-green-600'}
                />
                <MetricRow
                  name="Max drawdown" sub="Largest fall from a peak this year"
                  value={`${risk.max_drawdown.toFixed(1)}%`} valueClass="text-red-600"
                />
                <MetricRow
                  name="Value at Risk (95%)" sub="A bad day: loss exceeded on 1 day in 20"
                  value={`${risk.value_at_risk.toFixed(2)}%`}
                  note={formatINR(risk.value_at_risk_amount)}
                />
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Based on {data.history_days} trading days. Annualised return {returns?.annualized.toFixed(1)}%.
                </p>
              </div>
            ) : (
              <p className="text-sm text-gray-500 dark:text-gray-400">Not enough price history yet to measure risk.</p>
            )}
          </CardContent>
        </Card>

        {/* Sector Allocation */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <PieChart className="w-5 h-5 text-blue-600" />
              Sector Allocation
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {data.sectors.map((sector, index) => {
                const color = SECTOR_COLORS[index % SECTOR_COLORS.length];
                return (
                  <div key={sector.name} className="space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className={`w-3 h-3 rounded-full ${color}`}></div>
                        <span className="text-sm font-medium text-gray-900 dark:text-white">{sector.name}</span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-xs text-gray-500 dark:text-gray-400">{formatINR(sector.value)}</span>
                        <span className="text-sm font-medium text-gray-900 dark:text-white">{sector.percentage.toFixed(1)}%</span>
                      </div>
                    </div>
                    <div className="h-2 bg-gray-100 dark:bg-gray-700 rounded-full overflow-hidden">
                      <div className={`h-full ${color} rounded-full transition-all duration-500`} style={{ width: `${sector.percentage}%` }}></div>
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Health checks */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Target className="w-5 h-5 text-green-600" />
            Portfolio Health Check
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {data.checks.map((check) => {
              const good = check.status === 'good';
              return (
                <div
                  key={check.title}
                  className={`p-4 rounded-lg border ${good
                    ? 'bg-green-50 dark:bg-green-900/20 border-green-200 dark:border-green-800'
                    : 'bg-yellow-50 dark:bg-yellow-900/20 border-yellow-200 dark:border-yellow-800'}`}
                >
                  <div className="flex items-center gap-2 mb-2">
                    {good ? <CheckCircle className="w-5 h-5 text-green-600" /> : <AlertTriangle className="w-5 h-5 text-yellow-600" />}
                    <span className={`font-medium ${good ? 'text-green-800 dark:text-green-400' : 'text-yellow-800 dark:text-yellow-400'}`}>
                      {check.title}
                    </span>
                  </div>
                  <p className={`text-sm ${good ? 'text-green-700 dark:text-green-300' : 'text-yellow-700 dark:text-yellow-300'}`}>
                    {check.message}
                  </p>
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
