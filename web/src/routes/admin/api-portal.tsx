import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDownLeft,
  ArrowUpRight,
  CheckCircle2,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  Wallet,
} from "lucide-react";
import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/button";
import { apiClient, type ApiPortalTransactionRow } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatNPR } from "@/lib/format";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

export const Route = createFileRoute("/admin/api-portal")({
  component: ApiPortalDashboardPage,
});

function ApiPortalDashboardPage() {
  const { user } = useAuth();
  const isSuper = Boolean(user?.is_superuser);
  const queryClient = useQueryClient();

  const dashQuery = useQuery({
    queryKey: ["admin", "api-portal", "dashboard"],
    queryFn: () => apiClient.adminApiPortalDashboard(),
  });

  const toggleMutation = useMutation({
    mutationFn: (row: ApiPortalTransactionRow) =>
      apiClient.adminApiPortalToggleCheck({
        model_type: row.model_type,
        object_id: row.object_id,
        is_check: !row.is_check,
      }),
    onSuccess: (res) => {
      toast.success(res.is_check ? "Marked as Checked" : "Marked as Unchecked");
      queryClient.invalidateQueries({ queryKey: ["admin", "api-portal"] });
    },
    onError: (err: Error) => toast.error(err.message || "Failed to update check status"),
  });

  const data = dashQuery.data;

  return (
    <AdminShell
      title="API Partner Dashboard"
      description="Dedicated overview for Developer API Partners, Payin Deposits, Bank/Wallet Withdraws, and Audit Checks."
      actions={
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => dashQuery.refetch()}
            disabled={dashQuery.isFetching}
          >
            <RefreshCw className={cn("mr-1.5 size-3.5", dashQuery.isFetching && "animate-spin")} />
            Refresh
          </Button>
          <Button asChild size="sm">
            <Link to="/admin/api-users">Manage Partners</Link>
          </Button>
        </div>
      }
    >
      <div className="space-y-5">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>API Partners</span>
              <KeyRound className="size-4 text-emerald-600" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900 tabular">
              {data?.partners.total ?? "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {data?.partners.active ?? 0} active · {data?.partners.payin_enabled ?? 0} payin ·{" "}
              {data?.partners.payout_enabled ?? 0} payout
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Partner Wallet Float</span>
              <Wallet className="size-4 text-sky-600" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900 tabular">
              {data ? formatNPR(data.partners.wallet_float) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">Combined API partner balances</p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>API Deposits (Payin)</span>
              <ArrowDownLeft className="size-4 text-emerald-600" />
            </div>
            <p className="mt-2 text-2xl font-bold text-emerald-700 tabular">
              {data ? formatNPR(data.deposits.volume) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Today: {data ? formatNPR(data.deposits.today_volume) : "—"} ({data?.deposits.approved ?? 0} ok /{" "}
              {data?.deposits.pending ?? 0} pending)
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>API Withdraws (Payout)</span>
              <ArrowUpRight className="size-4 text-amber-600" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900 tabular">
              {data ? formatNPR(data.withdraws.volume) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Today: {data ? formatNPR(data.withdraws.today_volume) : "—"} ({data?.withdraws.success ?? 0} ok /{" "}
              {data?.withdraws.pending ?? 0} pending)
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Link
            to="/admin/api-portal/transactions"
            className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 transition-colors hover:bg-emerald-50"
          >
            <div>
              <p className="text-xs font-semibold text-emerald-800 uppercase tracking-wider">
                Checked Transactions (Green)
              </p>
              <p className="mt-1 text-2xl font-bold text-emerald-900 tabular">
                {data?.checks.checked ?? 0}
              </p>
            </div>
            <CheckCircle2 className="size-8 text-emerald-600" />
          </Link>

          <Link
            to="/admin/api-portal/transactions"
            className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50/70 p-4 transition-colors hover:bg-red-50"
          >
            <div>
              <p className="text-xs font-semibold text-red-800 uppercase tracking-wider">
                Unchecked Transactions (Red)
              </p>
              <p className="mt-1 text-2xl font-bold text-red-900 tabular">
                {data?.checks.unchecked ?? 0}
              </p>
            </div>
            <ShieldAlert className="size-8 text-red-600" />
          </Link>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white shadow-2xs">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">7-Day API Volume</h2>
              <p className="text-xs text-slate-500">Daily successful API deposits vs API withdraws</p>
            </div>
            <Link
              to="/admin/api-portal/reports"
              className="text-xs font-semibold text-emerald-700 hover:underline"
            >
              Full Report →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Date</th>
                  <th className="px-4 py-2 font-medium text-right">API Deposits</th>
                  <th className="px-4 py-2 font-medium text-right">API Withdraws</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.volume_series ?? []).map((row) => (
                  <tr key={row.date} className="hover:bg-slate-50/60">
                    <td className="px-4 py-2 font-medium text-slate-800">{row.label}</td>
                    <td className="px-4 py-2 text-right font-semibold text-emerald-700 tabular">
                      {formatNPR(row.deposits)}
                    </td>
                    <td className="px-4 py-2 text-right font-semibold text-slate-900 tabular">
                      {formatNPR(row.withdraws)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white shadow-2xs">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent API Transactions</h2>
              <p className="text-xs text-slate-500">
                Shows real customer number, partner before/after balance, and Super Admin check flag
              </p>
            </div>
            <Link
              to="/admin/api-portal/transactions"
              className="text-xs font-semibold text-emerald-700 hover:underline"
            >
              View All →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Check</th>
                  <th className="px-4 py-2 font-medium">Type</th>
                  <th className="px-4 py-2 font-medium">API Partner</th>
                  <th className="px-4 py-2 font-medium">Customer</th>
                  <th className="px-4 py-2 font-medium text-right">Amount</th>
                  <th className="px-4 py-2 font-medium text-right">Before → After</th>
                  <th className="px-4 py-2 font-medium">Status</th>
                  <th className="px-4 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.recent_transactions ?? []).map((row) => (
                  <tr key={row.uid} className="hover:bg-slate-50/60">
                    <td className="px-4 py-2">
                      <button
                        type="button"
                        disabled={!isSuper || toggleMutation.isPending}
                        onClick={() => isSuper && toggleMutation.mutate(row)}
                        title={
                          isSuper
                            ? "Click to toggle check status"
                            : "Only Super Admin can check or uncheck"
                        }
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold border transition-colors",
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
                        {row.is_check ? "Checked" : "Unchecked"}
                      </button>
                    </td>
                    <td className="px-4 py-2 font-medium text-slate-800">{row.kind_label}</td>
                    <td className="px-4 py-2">
                      <div className="font-medium text-slate-900">
                        {row.partner_business_name || row.partner_name}
                      </div>
                      <div className="text-[11px] text-slate-500 font-mono">{row.partner_phone}</div>
                    </td>
                    <td className="px-4 py-2">
                      <div className="font-mono font-medium text-slate-900">
                        {row.customer_phone || "—"}
                      </div>
                      {row.customer_name ? (
                        <div className="text-[11px] text-slate-500">{row.customer_name}</div>
                      ) : null}
                    </td>
                    <td className="px-4 py-2 text-right font-semibold text-slate-900 tabular">
                      {formatNPR(row.amount)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-[11px] text-slate-600 tabular">
                      {row.balance_before !== null ? formatNPR(row.balance_before) : "—"} →{" "}
                      {row.balance_after !== null ? formatNPR(row.balance_after) : "—"}
                    </td>
                    <td className="px-4 py-2 uppercase text-[11px] font-semibold text-slate-700">
                      {row.status}
                    </td>
                    <td className="px-4 py-2 text-[11px] text-slate-500 whitespace-nowrap">
                      {formatDateTime(row.created_at)}
                    </td>
                  </tr>
                ))}
                {!dashQuery.isLoading && (data?.recent_transactions?.length ?? 0) === 0 && (
                  <tr>
                    <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                      No API transactions yet.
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
