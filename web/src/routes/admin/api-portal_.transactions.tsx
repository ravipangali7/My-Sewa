import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Download, RefreshCw, Search } from "lucide-react";
import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, type ApiPortalTransactionRow } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatNPR } from "@/lib/format";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

export const Route = createFileRoute("/admin/api-portal_/transactions")({
  component: ApiPortalTransactionsPage,
});

function ApiPortalTransactionsPage() {
  const { user, token } = useAuth();
  const isSuper = Boolean(user?.is_superuser);
  const queryClient = useQueryClient();

  const [kind, setKind] = useState<"all" | "deposit" | "withdraw">("all");
  const [checkFilter, setCheckFilter] = useState<"all" | "true" | "false">("all");
  const [statusFilter, setStatusFilter] = useState("");
  const [q, setQ] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const txQuery = useQuery({
    queryKey: [
      "admin",
      "api-portal",
      "transactions",
      kind,
      checkFilter,
      statusFilter,
      q,
      startDate,
      endDate,
    ],
    queryFn: () =>
      apiClient.adminApiPortalTransactions({
        kind,
        is_check: checkFilter,
        status: statusFilter || undefined,
        q,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      }),
  });

  const toggleMutation = useMutation({
    mutationFn: (row: ApiPortalTransactionRow) =>
      apiClient.adminApiPortalToggleCheck({
        model_type: row.model_type,
        object_id: row.object_id,
        is_check: !row.is_check,
      }),
    onSuccess: (res) => {
      toast.success(res.is_check ? "Transaction marked Checked (Green)" : "Transaction marked Unchecked (Red)");
      queryClient.invalidateQueries({ queryKey: ["admin", "api-portal"] });
    },
    onError: (err: Error) => toast.error(err.message || "Only Super Admin can toggle check"),
  });

  const handleExportCsv = () => {
    const params = new URLSearchParams();
    if (kind !== "all") params.set("kind", kind);
    if (checkFilter !== "all") params.set("is_check", checkFilter);
    if (statusFilter) params.set("status", statusFilter);
    if (q.trim()) params.set("q", q.trim());
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    params.set("export", "csv");
    const url = `/api/admin/api-portal/transactions/?${params.toString()}`;
    fetch(url, { headers: token ? { Authorization: `Token ${token}` } : {} })
      .then((r) => r.blob())
      .then((blob) => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "api-partner-transactions.csv";
        a.click();
      })
      .catch(() => toast.error("Failed to export CSV"));
  };

  const items = txQuery.data?.items ?? [];
  const stats = txQuery.data?.stats;

  return (
    <AdminShell
      title="API Partner Transactions"
      description="All API deposits & withdraws with real customer phone, partner before/after balance, and Super Admin verification."
      actions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleExportCsv}>
            <Download className="mr-1.5 size-3.5" />
            CSV
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => txQuery.refetch()}
            disabled={txQuery.isFetching}
          >
            <RefreshCw className={cn("mr-1.5 size-3.5", txQuery.isFetching && "animate-spin")} />
            Refresh
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <p className="text-[11px] text-slate-500">Total</p>
            <p className="text-lg font-bold text-slate-900 tabular">{stats?.total ?? 0}</p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <p className="text-[11px] text-slate-500">Deposits</p>
            <p className="text-lg font-bold text-emerald-700 tabular">{stats?.deposits ?? 0}</p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <p className="text-[11px] text-slate-500">Withdraws</p>
            <p className="text-lg font-bold text-amber-700 tabular">{stats?.withdraws ?? 0}</p>
          </div>
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
            <p className="text-[11px] text-emerald-700">Checked (Green)</p>
            <p className="text-lg font-bold text-emerald-900 tabular">{stats?.checked ?? 0}</p>
          </div>
          <div className="rounded-lg border border-red-200 bg-red-50 p-3">
            <p className="text-[11px] text-red-700">Unchecked (Red)</p>
            <p className="text-lg font-bold text-red-900 tabular">{stats?.unchecked ?? 0}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="absolute left-2.5 top-2.5 size-3.5 text-slate-400" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search partner, customer phone, reference, order..."
              className="h-8 pl-8 text-xs"
            />
          </div>
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as "all" | "deposit" | "withdraw")}
            className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
          >
            <option value="all">All Types</option>
            <option value="deposit">Deposits Only</option>
            <option value="withdraw">Withdraws Only</option>
          </select>
          <select
            value={checkFilter}
            onChange={(e) => setCheckFilter(e.target.value as "all" | "true" | "false")}
            className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
          >
            <option value="all">All Check States</option>
            <option value="true">Checked (Green)</option>
            <option value="false">Unchecked (Red)</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="success">Success / Approved</option>
            <option value="pending">Pending</option>
            <option value="processing">Processing</option>
            <option value="failed">Failed</option>
          </select>
          <Input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="h-8 w-36 text-xs"
          />
          <Input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="h-8 w-36 text-xs"
          />
        </div>

        <div className="rounded-lg border border-slate-200 bg-white shadow-2xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2.5 font-medium">is_check</th>
                  <th className="px-3 py-2.5 font-medium">Type</th>
                  <th className="px-3 py-2.5 font-medium">API Partner</th>
                  <th className="px-3 py-2.5 font-medium">Customer Real Info</th>
                  <th className="px-3 py-2.5 font-medium text-right">Amount</th>
                  <th className="px-3 py-2.5 font-medium text-right">Partner Before</th>
                  <th className="px-3 py-2.5 font-medium text-right">Partner After</th>
                  <th className="px-3 py-2.5 font-medium">Reference</th>
                  <th className="px-3 py-2.5 font-medium">Status</th>
                  <th className="px-3 py-2.5 font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((row) => (
                  <tr key={row.uid} className="hover:bg-slate-50/60">
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        disabled={!isSuper || toggleMutation.isPending}
                        onClick={() => isSuper && toggleMutation.mutate(row)}
                        title={
                          isSuper
                            ? "Click to toggle check"
                            : "Only Super Admin can check or uncheck"
                        }
                        className={cn(
                          "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold border transition-colors",
                          row.is_check
                            ? "bg-emerald-50 text-emerald-700 border-emerald-300"
                            : "bg-red-50 text-red-700 border-red-300",
                          isSuper ? "cursor-pointer hover:opacity-85" : "cursor-not-allowed opacity-80",
                        )}
                      >
                        <span
                          className={cn(
                            "size-2 rounded-full",
                            row.is_check ? "bg-emerald-600" : "bg-red-600",
                          )}
                        />
                        {row.is_check ? "True" : "False"}
                      </button>
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={cn(
                          "inline-block rounded-xs px-1.5 py-0.5 text-[10px] font-semibold",
                          row.kind === "deposit"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-800",
                        )}
                      >
                        {row.kind_label}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-medium text-slate-900">
                        {row.partner_business_name || row.partner_name}
                      </div>
                      <div className="text-[11px] font-mono text-slate-500">{row.partner_phone}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-mono font-semibold text-slate-900">
                        {row.customer_phone || "—"}
                      </div>
                      {row.customer_name && (
                        <div className="text-[11px] text-slate-700">{row.customer_name}</div>
                      )}
                      {row.customer_detail && (
                        <div className="text-[10px] text-slate-500">{row.customer_detail}</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-right font-semibold text-slate-900 tabular">
                      {formatNPR(row.amount)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-[11px] text-slate-600 tabular">
                      {row.balance_before !== null ? formatNPR(row.balance_before) : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-[11px] font-semibold text-slate-900 tabular">
                      {row.balance_after !== null ? formatNPR(row.balance_after) : "—"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600">
                      {row.reference}
                    </td>
                    <td className="px-3 py-2.5 uppercase text-[11px] font-semibold text-slate-700">
                      {row.status}
                    </td>
                    <td className="px-3 py-2.5 text-[11px] text-slate-500 whitespace-nowrap">
                      {formatDateTime(row.created_at)}
                    </td>
                  </tr>
                ))}
                {!txQuery.isLoading && items.length === 0 && (
                  <tr>
                    <td colSpan={10} className="px-4 py-8 text-center text-slate-400">
                      No API transactions match these filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
