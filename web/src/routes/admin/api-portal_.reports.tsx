import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient } from "@/lib/api";
import { formatNPR } from "@/lib/format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/admin/api-portal_/reports")({
  component: ApiPortalReportsPage,
});

function ApiPortalReportsPage() {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [partnerId, setPartnerId] = useState("");

  const partnersQuery = useQuery({
    queryKey: ["admin", "api-users"],
    queryFn: () => apiClient.adminApiUsers(),
  });

  const reportQuery = useQuery({
    queryKey: ["admin", "api-portal", "reports", startDate, endDate, partnerId],
    queryFn: () =>
      apiClient.adminApiPortalReports({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        partner_id: partnerId || undefined,
      }),
  });

  const data = reportQuery.data;
  const s = data?.summary;

  return (
    <AdminShell
      title="API Partner Reports"
      description="Dedicated financial report for API Partner deposits, withdraws, fees, and Super Admin check audit."
      actions={
        <Button
          variant="outline"
          size="sm"
          onClick={() => reportQuery.refetch()}
          disabled={reportQuery.isFetching}
        >
          <RefreshCw className={cn("mr-1.5 size-3.5", reportQuery.isFetching && "animate-spin")} />
          Refresh
        </Button>
      }
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-3">
          <Input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="h-8 w-40 text-xs"
          />
          <Input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="h-8 w-40 text-xs"
          />
          <select
            value={partnerId}
            onChange={(e) => setPartnerId(e.target.value)}
            className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
          >
            <option value="">All API Partners</option>
            {(partnersQuery.data?.items ?? []).map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.business_name || `${p.first_name} ${p.last_name}`.trim() || p.phone} ({p.phone})
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">API Deposit Volume</p>
            <p className="mt-1 text-xl font-bold text-emerald-700 tabular">
              {s ? formatNPR(s.deposit_volume) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {s?.deposit_success_count ?? 0} / {s?.deposit_count ?? 0} approved · Fees:{" "}
              {s ? formatNPR(s.deposit_fees) : "—"}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">API Withdraw Volume</p>
            <p className="mt-1 text-xl font-bold text-slate-900 tabular">
              {s ? formatNPR(s.withdraw_volume) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {s?.withdraw_success_count ?? 0} / {s?.withdraw_count ?? 0} success · Fees:{" "}
              {s ? formatNPR(s.withdraw_fees) : "—"}
            </p>
          </div>
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
            <p className="text-xs text-emerald-700">Checked (Green)</p>
            <p className="mt-1 text-xl font-bold text-emerald-900 tabular">
              {s?.checked_count ?? 0}
            </p>
          </div>
          <div className="rounded-lg border border-red-200 bg-red-50 p-4">
            <p className="text-xs text-red-700">Unchecked (Red)</p>
            <p className="mt-1 text-xl font-bold text-red-900 tabular">
              {s?.unchecked_count ?? 0}
            </p>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white shadow-2xs overflow-hidden">
          <div className="border-b border-slate-100 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Per-Partner Breakdown</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Partner</th>
                  <th className="px-4 py-2 font-medium text-right">Wallet Balance</th>
                  <th className="px-4 py-2 font-medium text-right">Deposits</th>
                  <th className="px-4 py-2 font-medium text-right">Withdraws</th>
                  <th className="px-4 py-2 font-medium text-right">Checked</th>
                  <th className="px-4 py-2 font-medium text-right">Unchecked</th>
                  <th className="px-4 py-2 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.partner_breakdown ?? []).map((p) => (
                  <tr key={p.partner_id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-slate-900">{p.business_name || p.name}</div>
                      <div className="text-[11px] font-mono text-slate-500">{p.phone}</div>
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-slate-900 tabular">
                      {formatNPR(p.wallet_balance)}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular">
                      <span className="font-semibold text-emerald-700">
                        {formatNPR(p.deposit_volume)}
                      </span>{" "}
                      <span className="text-slate-400">({p.deposit_count})</span>
                    </td>
                    <td className="px-4 py-2.5 text-right tabular">
                      <span className="font-semibold text-slate-900">
                        {formatNPR(p.withdraw_volume)}
                      </span>{" "}
                      <span className="text-slate-400">({p.withdraw_count})</span>
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-emerald-700 tabular">
                      {p.checked_count}
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-red-700 tabular">
                      {p.unchecked_count}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <Link
                        to="/admin/api-users/$userId"
                        params={{ userId: String(p.partner_id) }}
                        className="font-semibold text-emerald-700 hover:underline"
                      >
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
