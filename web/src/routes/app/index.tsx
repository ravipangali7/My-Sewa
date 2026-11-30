import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import {
  Bell,
  ChevronRight,
  Eye,
  EyeOff,
  ArrowDownToLine,
  Send,
  History,
  Smartphone,
  Redo2,
  Wifi,
  Signal,
  Droplets,
  Zap,
  CirclePlus,
  User,
  Coins,
} from "lucide-react";
import { UserShell } from "@/components/layout/UserShell";
import { DealerMenuButton } from "@/components/layout/PortalShell";
import { MountainBackdrop } from "@/components/home/MountainBackdrop";
import { WalletIllustration } from "@/components/home/WalletIllustration";
import { HomePopupDialog } from "@/components/home/HomePopupDialog";
import { LanguageToggle } from "@/components/LanguageToggle";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { apiClient } from "@/lib/api";
import { buildActivity, tdsChargeCaption } from "@/lib/activity";
import { MerchantDashboard } from "@/components/merchant/MerchantDashboard";
import { buildNotifications } from "@/lib/notifications";
import { useAuth } from "@/lib/auth";
import { isNetworkRole } from "@/lib/auth-destination";
import { cn } from "@/lib/utils";
import { useSiteBranding } from "@/hooks/use-site-branding";
import { liveQueryOptions, settingsQueryOptions } from "@/lib/refresh";
import { isAccountPending, canFundTransfer, canWalletAdjust, isWalletBlocked, isWalletFrozen } from "@/lib/account-status";
import { AccountPendingBanner } from "@/components/AccountPendingBanner";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { MessengerChatIcon } from "@/components/support-chat/MessengerChatIcon";
import { SupportChatUnreadBadge, useSupportChatUnread } from "@/hooks/use-support-chat-unread";
import { toast } from "sonner";

export const Route = createFileRoute("/app/")({
  head: () => ({
    meta: [
      { title: "Wallet Home — MySewa" },
      {
        name: "description",
        content:
          "Your MySewa business wallet balance in NPR with quick access to load, top-up and bank transfer.",
      },
      { property: "og:title", content: "Wallet Home — MySewa" },
      { property: "og:description", content: "Balance, quick actions and recent wallet activity." },
    ],
  }),
  component: WalletHome,
});

const ACTIONS = [
  {
    to: "/app/transfer",
    labelKey: "home.fundTransfer" as const satisfies MessageKey,
    icon: Send,
    iconBg: "bg-[#22C55E]",
  },
  {
    to: "/app/topup",
    labelKey: "home.topUp" as const satisfies MessageKey,
    icon: Smartphone,
    iconBg: "bg-[#F59E0B]",
  },
  {
    to: "/app/data-topup",
    labelKey: "home.dataTopup" as const satisfies MessageKey,
    icon: Signal,
    iconBg: "bg-[#8B5CF6]",
  },
  {
    to: "/app/internet",
    labelKey: "home.internet" as const satisfies MessageKey,
    icon: Wifi,
    iconBg: "bg-[#0EA5E9]",
  },
  {
    to: "/app/water",
    labelKey: "home.water" as const satisfies MessageKey,
    icon: Droplets,
    iconBg: "bg-[#06B6D4]",
  },
  {
    to: "/app/electricity",
    labelKey: "home.electricity" as const satisfies MessageKey,
    icon: Zap,
    iconBg: "bg-[#EAB308]",
  },
  {
    to: "/app/remittance",
    labelKey: "home.receiveRemittance" as const satisfies MessageKey,
    icon: ArrowDownToLine,
    iconBg: "bg-[#2563EB]",
  },
  {
    to: "/app/history",
    labelKey: "home.history" as const satisfies MessageKey,
    icon: History,
    iconBg: "bg-[#7C3AED]",
  },
  {
    to: "/app/profile",
    labelKey: "home.profile" as const satisfies MessageKey,
    icon: User,
    iconBg: "bg-[#E11D48]",
  },
] as const;

function formatRu(value: string | number) {
  const n = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(n)) return "रु. —";
  return `रु. ${n.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatTxStamp(iso: string) {
  const d = new Date(iso);
  const date = d.toLocaleDateString("en-CA"); // YYYY-MM-DD
  const time = d.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  });
  return `${date} ${time}`;
}

function formatPhone(phone: string) {
  const digits = phone.replace(/\D/g, "");
  if (digits.startsWith("977") && digits.length >= 12) {
    return `+977 ${digits.slice(3)}`;
  }
  if (digits.length === 10) return `+977 ${digits}`;
  if (phone.startsWith("+")) return phone;
  return phone ? `+977 ${phone}` : "";
}

function WalletHome() {
  const navigate = useNavigate();
  const { user, wallet } = useAuth();
  const { logoUrl } = useSiteBranding();
  const { t, locale } = useI18n();
  const accountPending = isAccountPending(user);
  const walletBlocked = isWalletBlocked(wallet);
  const walletFrozen = isWalletFrozen(wallet, user);
  const [balanceVisible, setBalanceVisible] = useState(true);
  const txQuery = useQuery({
    queryKey: ["wallet", "transactions"],
    queryFn: () => apiClient.walletTransactions(),
    ...liveQueryOptions(),
  });
  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: () => apiClient.settings(),
    ...settingsQueryOptions(),
  });
  const manualLoadEnabled =
    settingsQuery.data?.config?.payment?.deposits_enabled !== false &&
    !accountPending &&
    !walletFrozen;

  const activity = useMemo(
    () => (txQuery.data ? buildActivity(txQuery.data, t).slice(0, 3) : []),
    [txQuery.data, t, locale],
  );
  const unreadCount = useMemo(
    () =>
      txQuery.data
        ? buildNotifications(txQuery.data, t).filter((n) => n.unread).length
        : 0,
    [txQuery.data, t, locale],
  );
  const chatUnread = useSupportChatUnread();
  const chatUnreadCount = chatUnread.data?.count ?? 0;
  const dealerHome = isNetworkRole(user);
  const displayName =
    user?.business_name?.trim() ||
    user?.first_name?.trim() ||
    t("common.user");
  const initials = (
    user?.business_name?.trim()
      ? user.business_name
          .trim()
          .split(/\s+/)
          .map((s) => s[0])
          .join("")
      : [user?.first_name, user?.last_name]
          .filter(Boolean)
          .map((s) => s![0])
          .join("")
  )
    .slice(0, 2)
    .toUpperCase() || "MS";

  if (user?.is_api_user) {
    return (
      <UserShell title="Merchant Portal" hideHeader hideNav={false}>
        <MerchantDashboard initialTab="overview" />
      </UserShell>
    );
  }

  return (
    <UserShell title="MySewa" hideHeader>
      <HomePopupDialog />
      <div className="relative flex min-w-0 max-w-full flex-col bg-[#F3F5F8] lg:min-h-0 lg:rounded-2xl lg:overflow-hidden">
        {/* Header band */}
        <section
          className={cn(
            "relative shrink-0 overflow-hidden bg-[linear-gradient(105deg,#04275C_0%,#0A3D7A_28%,#0C5F8A_55%,#0A8A6A_82%,#10B981_100%)] px-4",
            dealerHome
              ? "pb-[56px] pt-[max(8px,var(--content-safe-top,var(--safe-area-top,env(safe-area-inset-top,0px))))]"
              : "pb-[72px] pt-[max(12px,var(--content-safe-top,var(--safe-area-top,env(safe-area-inset-top,0px))))]",
          )}
        >
          <MountainBackdrop className="pointer-events-none absolute inset-x-0 bottom-0 h-[58%] w-full opacity-90" />

          <div className="relative z-10 flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-1.5">
              {dealerHome ? <DealerMenuButton className="mt-0 shrink-0" /> : null}
              <div className="flex min-w-0 items-center gap-2.5">
                <img
                  src={logoUrl}
                  alt="MySewa"
                  className={cn(
                    "shrink-0 rounded-full object-cover shadow-[0_4px_14px_rgba(0,0,0,0.25)] ring-[2.5px] ring-white/40",
                    dealerHome ? "size-9" : "size-[44px]",
                  )}
                />
                <div className="min-w-0 leading-tight">
                  <p
                    className={cn(
                      "font-bold tracking-tight",
                      dealerHome ? "text-[17px]" : "text-[22px]",
                    )}
                  >
                    <span className="text-white">My</span>
                    <span className="text-[#6CFFAE]">Sewa</span>
                  </p>
                  {dealerHome ? null : (
                    <p className="mt-0.5 text-[11px] font-medium text-white/90">
                      {t("home.tagline")}
                    </p>
                  )}
                </div>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-0.5">
              <LanguageToggle {...(dealerHome ? { className: "mt-0" } : {})} />
              <Link
                to="/app/support-chat"
                aria-label={
                  chatUnreadCount > 0
                    ? `${t("nav.supportChat")}, ${
                        chatUnreadCount === 1
                          ? t("chat.newMessage")
                          : t("chat.newMessages", { count: chatUnreadCount })
                      }`
                    : t("nav.supportChat")
                }
                className={cn(
                  "relative flex size-10 items-center justify-center overflow-visible",
                  dealerHome ? "mt-0" : "mt-1",
                )}
              >
                <MessengerChatIcon
                  className={cn(
                    "drop-shadow-[0_2px_6px_rgba(0,0,0,0.35)]",
                    dealerHome ? "size-[30px]" : "size-[34px]",
                  )}
                />
                <SupportChatUnreadBadge
                  variant="icon"
                  className="top-0 right-0 ring-2 ring-white"
                />
              </Link>
              <Link
                to="/app/notifications"
                aria-label={t("home.notifications")}
                className={cn(
                  "relative flex size-10 items-center justify-center rounded-full text-white",
                  dealerHome ? "mt-0" : "mt-1",
                )}
              >
                <Bell className="size-[22px]" strokeWidth={1.75} />
                {unreadCount > 0 ? (
                  <span className="absolute top-1 right-1 flex size-[16px] items-center justify-center rounded-full bg-[#FF3B30] text-[9px] font-bold text-white ring-2 ring-[#0B4A8F]/70">
                    {unreadCount > 9 ? "9+" : unreadCount}
                  </span>
                ) : null}
              </Link>
            </div>
          </div>

          {dealerHome ? null : (
            <Link
              to="/app/profile"
              aria-label={t("home.openProfile")}
              className="relative z-10 mt-5 flex items-center gap-3 rounded-2xl outline-none transition-opacity active:opacity-90"
            >
              <Avatar className="size-[52px] ring-2 ring-white/40 shadow-md">
                {user?.avatar_url ? <AvatarImage src={user.avatar_url} alt={displayName} /> : null}
                <AvatarFallback className="bg-white/20 text-sm font-semibold text-white">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <div className="min-w-0">
                <p className="truncate text-[18px] font-bold text-white">
                  {t("home.greeting", { name: displayName })}
                </p>
                <p className="mt-0.5 text-[13px] font-medium text-white/80">
                  {user ? formatPhone(user.phone) : ""}
                </p>
              </div>
            </Link>
          )}
        </section>

        {/* Content overlapping header */}
        <div className="relative z-20 -mt-10 flex flex-col space-y-4 px-4 pb-4">
          {/* Wallet card → credit / debit history */}
          <Link
            to="/app/wallet-history"
            aria-label={t("home.openWalletHistory")}
            className="relative block shrink-0 overflow-hidden rounded-[22px] bg-[linear-gradient(145deg,#062A5C_0%,#0B3B7A_38%,#0B5588_68%,#0A6E78_100%)] px-5 pb-5 pt-4 shadow-[0_14px_36px_-10px_rgba(6,42,92,0.55)] transition-transform active:scale-[0.99]"
          >
            <div
              className="pointer-events-none absolute inset-0 opacity-50"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 18% 78%, rgba(125,211,252,0.45) 0 1.2px, transparent 1.8px), radial-gradient(circle at 72% 72%, rgba(165,243,252,0.35) 0 1px, transparent 1.6px), radial-gradient(circle at 88% 58%, rgba(103,232,249,0.3) 0 1.4px, transparent 2.2px), radial-gradient(circle at 55% 85%, rgba(110,231,183,0.25) 0 1px, transparent 1.5px)",
                backgroundSize: "26px 26px, 34px 34px, 20px 20px, 30px 30px",
              }}
            />

            <div className="relative z-10 flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5 text-white">
                <span className="text-[13px] font-medium tracking-wide">{t("home.wallet")}</span>
                <button
                  type="button"
                  aria-label={balanceVisible ? t("home.hideBalance") : t("home.showBalance")}
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    setBalanceVisible((v) => !v);
                  }}
                  className="inline-flex size-7 items-center justify-center rounded-full text-white/90"
                >
                  {balanceVisible ? (
                    <Eye className="size-[16px]" strokeWidth={1.75} />
                  ) : (
                    <EyeOff className="size-[16px]" strokeWidth={1.75} />
                  )}
                </button>
              </div>
              <span className="shrink-0 rounded-full bg-[#22C55E] px-2.5 py-1 text-[10px] font-semibold tracking-wide text-white shadow-sm">
                {t("home.remittanceReceived")}
              </span>
            </div>

            <div className="relative z-10 mt-3 flex items-end justify-between gap-2">
              <div className="min-w-0">
                <p className="tabular text-[34px] leading-none font-bold tracking-tight text-white">
                  {wallet
                    ? balanceVisible
                      ? formatRu(wallet.balance)
                      : "रु. ••••••"
                    : "रु. —"}
                </p>
                {manualLoadEnabled ? (
                  <button
                    type="button"
                    aria-label={t("home.manualWalletLoad")}
                    title={t("home.manualWalletLoad")}
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      void navigate({ to: "/app/load" });
                    }}
                    className="mt-2.5 inline-flex items-center gap-1.5 rounded-full bg-white/15 px-2.5 py-1.5 text-white shadow-sm ring-1 ring-white/25 backdrop-blur-sm transition-colors hover:bg-white/25"
                  >
                    <CirclePlus className="size-4" strokeWidth={2.25} />
                    <span className="text-[11px] font-semibold tracking-wide">
                      {t("home.manualWalletLoad")}
                    </span>
                  </button>
                ) : (
                  <p className="mt-2 text-[11px] font-medium text-white/75">
                    {t("home.balanceCaption")}
                  </p>
                )}
              </div>
              <WalletIllustration className="mb-[-4px] h-[88px] w-[108px] shrink-0" />
            </div>
          </Link>

          {(accountPending || walletBlocked || walletFrozen) ? <AccountPendingBanner /> : null}

          {/* GGR & Payment API Banner for API users */}
          {user?.is_api_user && (
            <Link
              to="/app"
              search={{ tab: "payment-api" } as any}
              className="relative flex items-center justify-between overflow-hidden rounded-2xl bg-gradient-to-r from-amber-600 via-amber-500 to-yellow-600 p-4 text-white shadow-md transition hover:opacity-95"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/20 backdrop-blur-sm">
                  <Coins className="h-6 w-6 text-yellow-100" />
                </div>
                <div>
                  <div className="text-xs font-bold uppercase tracking-wider text-amber-100">
                    Developer Payment API
                  </div>
                  <div className="text-sm font-medium text-white">
                    Payin Deposits, Bank Payouts & API Keys
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1 text-xs font-semibold bg-white/20 px-3 py-1.5 rounded-full">
                <span>Manage</span>
                <ChevronRight className="h-4 w-4" />
              </div>
            </Link>
          )}

          {/* Quick actions */}
          <section className="grid shrink-0 grid-cols-3 gap-2.5">
            {ACTIONS.map((a) => {
              const transferBlocked =
                a.to === "/app/transfer" &&
                !canFundTransfer(user) &&
                !canWalletAdjust(user);
              const outbound =
                a.to === "/app/transfer" ||
                a.to === "/app/topup" ||
                a.to === "/app/data-topup" ||
                a.to === "/app/internet" ||
                a.to === "/app/water" ||
                a.to === "/app/electricity";
              const remittance = a.to === "/app/remittance";
              const blocked =
                (accountPending && (outbound || remittance)) ||
                (walletFrozen && (outbound || remittance)) ||
                (walletBlocked && outbound) ||
                transferBlocked;
              if (blocked) {
                return (
                  <button
                    key={a.to}
                    type="button"
                    onClick={() =>
                      toast.error(
                        walletFrozen && (outbound || remittance) && !accountPending
                          ? t("account.walletFrozen")
                          : walletBlocked && outbound && !accountPending
                          ? t("account.walletBlocked")
                          : transferBlocked && !accountPending
                            ? t("transfer.walletDisabledError")
                            : t("account.pending"),
                      )
                    }
                    className="flex flex-col items-center gap-2 rounded-2xl bg-white px-1.5 py-3.5 opacity-70 shadow-[0_4px_16px_-6px_rgba(16,24,40,0.14)] transition-transform active:scale-[0.97]"
                  >
                    <span
                      className={cn(
                        "flex size-11 items-center justify-center rounded-full text-white shadow-sm",
                        a.iconBg,
                      )}
                    >
                      <a.icon className="size-5" strokeWidth={2.25} />
                    </span>
                    <span className="text-center text-[11px] leading-tight font-semibold text-[#0B2B4A]">
                      {t(a.labelKey)}
                    </span>
                  </button>
                );
              }
              return (
                <Link
                  key={a.to}
                  to={a.to}
                  className="flex flex-col items-center gap-2 rounded-2xl bg-white px-1.5 py-3.5 shadow-[0_4px_16px_-6px_rgba(16,24,40,0.14)] transition-transform active:scale-[0.97]"
                >
                  <span
                    className={cn(
                      "flex size-11 items-center justify-center rounded-full text-white shadow-sm",
                      a.iconBg,
                    )}
                  >
                    <a.icon className="size-5" strokeWidth={2.25} />
                  </span>
                  <span className="text-center text-[11px] leading-tight font-semibold text-[#0B2B4A]">
                    {t(a.labelKey)}
                  </span>
                </Link>
              );
            })}
          </section>

          {/* Recent transactions */}
          <section className="shrink-0">
            <div className="mb-2.5 flex items-center justify-between px-0.5">
              <h2 className="text-[16px] font-bold text-[#0B2B4A]">{t("home.recentTx")}</h2>
              <Link
                to="/app/history"
                className="inline-flex items-center gap-0.5 rounded-full bg-[#DCEBFA] px-3 py-1 text-[11px] font-semibold text-[#3B7FC4]"
              >
                {t("home.viewAll")}
                <ChevronRight className="size-3.5 stroke-[2.5px]" />
              </Link>
            </div>

            {txQuery.isLoading ? (
              <div className="rounded-2xl bg-white px-4 py-8 text-center text-sm text-muted-foreground shadow-[0_4px_16px_-6px_rgba(16,24,40,0.12)]">
                {t("home.loadingActivity")}
              </div>
            ) : activity.length === 0 ? (
              <div className="rounded-2xl bg-white px-4 py-8 text-center text-sm text-muted-foreground shadow-[0_4px_16px_-6px_rgba(16,24,40,0.12)]">
                {t("home.noActivity")}
              </div>
            ) : (
              <ul className="overflow-hidden rounded-2xl bg-white shadow-[0_4px_16px_-6px_rgba(16,24,40,0.12)]">
                {activity.map((item, idx) => {
                  const rowClass = cn(
                    "flex w-full items-center gap-3 px-3.5 py-3.5 text-left transition-colors active:bg-[#F7F9FC]",
                    idx > 0 && "border-t border-[#EEF1F5]",
                  );
                  const tdsCaption = tdsChargeCaption(item, t);

                  return (
                    <li key={item.id}>
                      <Link
                        to="/app/history/$activityId"
                        params={{ activityId: item.id }}
                        className={rowClass}
                        aria-label={t("history.openStatement")}
                      >
                        <span
                          className={cn(
                            "flex size-10 shrink-0 items-center justify-center rounded-full",
                            item.credit
                              ? "bg-[#22C55E]/15 text-[#16A34A]"
                              : "bg-[#2563EB]/12 text-[#2563EB]",
                          )}
                        >
                          {item.credit ? (
                            <ArrowDownToLine className="size-[18px]" strokeWidth={2.25} />
                          ) : (
                            <Redo2 className="size-[18px]" strokeWidth={2.25} />
                          )}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[14px] font-semibold text-[#0B2B4A]">
                            {item.title}
                          </span>
                          <span className="mt-0.5 block truncate text-[11px] text-[#8A94A6]">
                            {formatTxStamp(item.created_at)}
                          </span>
                        </span>
                        <span
                          className={cn(
                            "tabular shrink-0 text-right text-[13px] font-bold",
                            item.credit ? "text-[#16A34A]" : "text-[#0B2B4A]",
                          )}
                        >
                          {item.credit ? "+" : "−"} {formatRu(item.amount)}
                          {tdsCaption ? (
                            <span className="mt-0.5 block max-w-32 text-[10px] font-semibold leading-tight text-destructive">
                              − {tdsCaption}
                            </span>
                          ) : null}
                        </span>
                        <span
                          className="ml-1 inline-flex size-7 shrink-0 items-center justify-center rounded-full text-[#C0C7D1]"
                          aria-hidden
                        >
                          <ChevronRight className="size-4" />
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      </div>
    </UserShell>
  );
}
