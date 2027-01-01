/** Componentes base. Úsalos siempre: ningún plugin define sus propios botones o campos. */
import { CaretDown, CheckCircle, Info, WarningCircle, X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import {
  type ButtonHTMLAttributes, type ComponentType, type CSSProperties, type ReactNode,
  useEffect, useId, useLayoutEffect, useRef, useState,
} from "react";
import { num, t } from "../core/i18n";
import { type Toast, useStore } from "../core/store";

export type IconType = ComponentType<{ size?: number | string; weight?: "regular" | "fill" | "bold"; "aria-hidden"?: boolean }>;

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "default" | "ghost" | "danger";
  icon?: IconType;
  busy?: boolean;
  pressed?: boolean;
}

export function Button({ variant = "default", icon: Icon, busy, pressed, children, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" className="ui-btn" data-variant={variant} data-busy={busy || undefined}
      aria-pressed={pressed} aria-busy={busy || undefined} disabled={disabled || busy} {...rest}>
      {Icon && !busy && <Icon size={16} aria-hidden />}
      {children}
    </button>
  );
}

interface IconButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> {
  icon: IconType;
  /** Obligatoria: es el nombre accesible y el texto de ayuda. */
  label: string;
  keys?: string;
  pressed?: boolean;
  size?: number;
}

export function IconButton({ icon: Icon, label, keys, pressed, size = 16, ...rest }: IconButtonProps) {
  return (
    <button type="button" className="ui-btn" data-icon data-tip={label} data-tip-keys={keys} aria-label={label}
      aria-keyshortcuts={keys} aria-pressed={pressed} {...rest}>
      <Icon size={size} weight={pressed ? "fill" : "regular"} aria-hidden />
    </button>
  );
}

export interface Option<T extends string> { value: T; label: string; icon?: IconType; disabled?: boolean }

export function Segmented<T extends string>({ value, options, onChange, label, iconOnly }: {
  value: T; options: Option<T>[]; onChange: (v: T) => void; label: string; iconOnly?: boolean;
}) {
  const id = useId();
  const ref = useRef<HTMLDivElement>(null);
  // Sin nada elegido todavía, se entra con el tabulador por la primera opción.
  const entry = options.some((o) => o.value === value) ? value : options.find((o) => !o.disabled)?.value;
  const move = (e: React.KeyboardEvent) => {
    const dir = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!dir) return;
    e.preventDefault();
    const on = options.filter((o) => !o.disabled);
    const next = on[(on.findIndex((o) => o.value === value) + dir + on.length) % on.length];
    if (!next) return;
    onChange(next.value);
    ref.current?.querySelector<HTMLElement>(`[data-value="${next.value}"]`)?.focus();
  };
  return (
    <div className="ui-seg" role="radiogroup" aria-label={label} ref={ref} onKeyDown={move}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} type="button" role="radio" aria-checked={on} tabIndex={o.value === entry ? 0 : -1} disabled={o.disabled}
            className="ui-seg-item" data-value={o.value} data-tip={o.label}
            aria-label={iconOnly ? o.label : undefined} onClick={() => !on && onChange(o.value)}>
            {on && <motion.span className="ui-seg-thumb" layoutId={id} layoutDependency={value} transition={{ type: "spring", stiffness: 420, damping: 38 }} />}
            {o.icon && <o.icon size={16} aria-hidden />}
            {!iconOnly && <span>{o.label}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** Con `wide` el campo va debajo de su etiqueta y ocupa todo el ancho: para nombres largos. */
export function Field({ label, children, hint, wide }: { label: string; children: (id: string) => ReactNode; hint?: string; wide?: boolean }) {
  const id = useId();
  return (
    <div className="ui-field" data-wide={wide || undefined}>
      <label htmlFor={id} data-tip={hint}>{label}</label>
      {children(id)}
    </div>
  );
}

/** Campo numérico con unidad. Acepta coma decimal; confirma con Intro o al salir; Escape revierte. Con `null` se ve vacío: aún no se sabe. */
export function NumberInput({ value, onCommit, unit, min, max, step = 1, digits = 2, empty, ...rest }: {
  value: number | null; onCommit: (v: number) => void; unit?: string; min?: number; max?: number; step?: number; digits?: number;
  id?: string; disabled?: boolean; "aria-label"?: string; /** Lo que significa dejarlo vacío. Vaciarlo entrega 0. */ empty?: string;
}) {
  const show = (v: number | null) => (v === null ? "" : num(v, digits, false));
  const own = useId();
  const [text, setText] = useState<string | null>(null);
  const blank = empty !== undefined && text?.trim() === "";
  const parsed = text === null ? value ?? NaN : Number(text.replace(",", "."));
  const bad = !Number.isFinite(parsed) || (text?.trim() === "" && !blank) || (min !== undefined && parsed < min) || (max !== undefined && parsed > max);
  const commit = () => {
    if (text === null) return;
    if (!bad && parsed !== value) onCommit(parsed);
    setText(null);
  };
  const nudge = (dir: number, e: React.KeyboardEvent) => {
    e.preventDefault();
    const next = (bad ? value ?? min ?? 0 : parsed) + dir * step * (e.shiftKey ? 10 : 1);
    setText(show(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, next))));
  };
  return (
    <span className="ui-number">
      <input className="ui-input" inputMode="decimal" style={unit && !(empty && (text ?? show(value)) === "") ? { paddingRight: `calc(${unit.length}ch + 16px)` } : undefined} value={text ?? show(value)} placeholder={empty ?? (value === null ? "?" : undefined)} aria-invalid={text !== null && bad}
        onChange={(e) => setText(e.target.value)} onBlur={commit} onFocus={(e) => e.target.select()}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit();
          else if (e.key === "Escape") { e.stopPropagation(); setText(null); }
          else if (e.key === "ArrowUp") nudge(1, e);
          else if (e.key === "ArrowDown") nudge(-1, e);
        }} {...rest} id={rest.id ?? own} />
      {unit && !(empty && (text ?? show(value)) === "") && <span className="ui-number-unit" aria-hidden>{unit}</span>}
    </span>
  );
}

export function Slider({ value, min, max, step = 0.01, onChange, onCommit, label, format, field }: {
  value: number; min: number; max: number; step?: number; onChange?: (v: number) => void; onCommit?: (v: number) => void;
  label: string; format?: (v: number) => string; /** Ocupa el sitio de la cifra, para poder escribirla. */ field?: ReactNode;
}) {
  const own = useId();
  const [live, setLive] = useState<number | null>(null);
  const shown = live ?? value;
  const fill = `${((shown - min) / (max - min || 1)) * 100}%`;
  const end = () => { if (live !== null) { onCommit?.(live); setLive(null); } };
  return (
    <div className="ui-slider">
      <input type="range" id={own} aria-label={label} aria-valuetext={format?.(shown)} min={min} max={max} step={step} value={shown}
        style={{ "--fill": fill } as CSSProperties}
        onChange={(e) => { const v = Number(e.target.value); setLive(v); onChange?.(v); }}
        onPointerUp={end} onKeyUp={end} onBlur={end} />
      {field ?? <output>{format ? format(shown) : shown}</output>}
    </div>
  );
}

export function Switch({ checked, onChange, id, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; id?: string; label?: string; disabled?: boolean }) {
  const own = useId();
  return (
    <span className="ui-switch">
      <input type="checkbox" role="switch" id={id ?? own} aria-label={label} checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span aria-hidden />
    </span>
  );
}

export function Section({ title, actions, children, id, folded = false }: { title: string; actions?: ReactNode; children: ReactNode; id: string; folded?: boolean }) {
  // closedSections guarda las que la persona cambió respecto a su estado inicial.
  const closed = useStore((s) => s.ui.closedSections.includes(id) !== folded);
  const toggle = useStore((s) => s.toggleSection);
  return (
    <section className="ui-section" aria-label={title}>
      <div className="ui-section-head">
        <button type="button" className="ui-section-toggle" aria-expanded={!closed} onClick={() => toggle(id)}>
          <CaretDown size={12} aria-hidden /><h2>{title}</h2>
        </button>
        {actions}
      </div>
      {!closed && <div className="ui-section-body">{children}</div>}
    </section>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="ui-empty"><strong>{title}</strong>{children}</div>;
}

/** Al empezar aún no hay nada que llenar: la barra se mueve para que se vea que está trabajando. */
export function Progress({ value: given, label, actor }: { value: number | null; label: string; actor?: string }) {
  const value = given === null || given < 0.03 ? null : given;
  return (
    <div className="ui-progress" role="progressbar" aria-label={label} data-actor={actor} data-indeterminate={value === null || undefined}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={value === null ? undefined : Math.round(value * 100)}>
      <span style={value === null ? undefined : { transform: `scaleX(${value})` }} />
    </div>
  );
}

export function Dialog({ open, onClose, title, children, actions }: { open: boolean; onClose: () => void; title: string; children?: ReactNode; actions?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} className="ui-dialog" aria-labelledby={id} onClose={onClose} onKeyDown={(e) => e.stopPropagation()}
      onPointerDown={(e) => {
        const r = ref.current!.getBoundingClientRect();
        if (e.target === ref.current && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) onClose();
      }}>
      <h2 id={id}>{title}</h2>
      {children}
      {actions && <div className="ui-dialog-actions">{actions}</div>}
    </dialog>
  );
}

export interface MenuItem { label: string; /** Segunda línea, para explicar. */ hint?: string; icon?: IconType; keys?: string; disabled?: boolean; run: () => void }

/** Botón que abre un menú anclado a él. `null` en items dibuja un separador. */
export function MenuButton({ items, children, ...rest }: { items: (MenuItem | null)[] } & ButtonProps) {
  const id = useId();
  const btn = useRef<HTMLSpanElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const place = () => {
    const b = btn.current!.getBoundingClientRect();
    const m = menu.current!;
    const right = b.left + 220 > innerWidth;
    // Aún no se ha medido: 28 px por opción y el relleno. Si no cabe debajo, se abre hacia arriba.
    const up = b.bottom + items.length * 28 + 18 > innerHeight && b.top > innerHeight / 2;
    m.style.top = up ? "auto" : `${b.bottom + 4}px`;
    m.style.bottom = up ? `${innerHeight - b.top + 4}px` : "auto";
    m.style.left = right ? "auto" : `${b.left}px`;
    m.style.right = right ? `${innerWidth - b.right}px` : "auto";
    m.style.transformOrigin = `${up ? "bottom" : "top"} ${right ? "right" : "left"}`;
  };
  const step = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const all = [...menu.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
    const i = all.indexOf(document.activeElement as HTMLButtonElement);
    all[(i + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
  };
  return (
    <>
      <span ref={btn}><Button variant="ghost" aria-haspopup="menu" {...rest} {...{ popoverTarget: id }}>{children}</Button></span>
      <div id={id} ref={menu} className="ui-menu" role="menu" popover="auto" onKeyDown={step}
        onBeforeToggle={(e) => { if (e.newState === "open") place(); }}
        onToggle={(e) => { if (e.newState === "open") menu.current?.querySelector("button")?.focus({ focusVisible: false } as FocusOptions); }}>
        {items.map((it, i) => it === null ? <hr key={i} /> : (
          <button key={it.label} type="button" role="menuitem" disabled={it.disabled}
            onClick={() => { menu.current?.hidePopover(); it.run(); }}>
            {it.icon && <it.icon size={16} aria-hidden />}{it.hint ? <span className="ui-menu-two">{it.label}<small>{it.hint}</small></span> : it.label}{it.keys && <Kbd>{it.keys}</Kbd>}
          </button>
        ))}
      </div>
    </>
  );
}

export const Kbd = ({ children }: { children: ReactNode }) => <kbd className="ui-kbd">{children}</kbd>;
export const Draft = () => <span className="ui-draft" data-tip={t("ui.draftHint")}>{t("ui.draft")}</span>;

/** Una sola ayuda flotante para todo elemento con data-tip. */
export function Tooltips() {
  const ref = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ text: string; keys?: string; rect: DOMRect } | null>(null);
  useEffect(() => {
    let timer = 0;
    let warm = 0, held = false;
    const show = (e: Event) => {
      const el = (e.target as Element).closest?.<HTMLElement>("[data-tip]");
      clearTimeout(timer);
      if (held) return;  // Arrastrando, se quedaría flotando donde empezó
      // Una ayuda que repite el texto que ya se lee sobra; si el texto está recogido por falta de sitio, hace falta.
      const said = el && [...el.children].some((c) => c.textContent === el.dataset.tip && c.getBoundingClientRect().width > 2);
      if (!el || said || (e.type === "focusin" && !el.matches(":focus-visible"))) { setTip(null); return; }
      const delay = performance.now() - warm < 400 ? 0 : 450;
      timer = window.setTimeout(() => {
        if (el.isConnected) setTip({ text: el.dataset.tip!, keys: el.dataset.tipKeys, rect: el.getBoundingClientRect() });
      }, delay);
    };
    const hide = () => { clearTimeout(timer); setTip((v) => { if (v) warm = performance.now(); return null; }); };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && hide();
    document.addEventListener("pointerover", show);
    document.addEventListener("focusin", show);
    document.addEventListener("focusout", hide);
    const press = () => { held = true; hide(); }, release = () => { held = false; };
    document.addEventListener("pointerdown", press);
    document.addEventListener("pointerup", release);
    document.addEventListener("pointercancel", release);
    document.addEventListener("keydown", esc);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("pointerover", show);
      document.removeEventListener("focusin", show);
      document.removeEventListener("focusout", hide);
      document.removeEventListener("pointerdown", press);
      document.removeEventListener("pointerup", release);
      document.removeEventListener("pointercancel", release);
      document.removeEventListener("keydown", esc);
    };
  }, []);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!tip || !el) return;
    el.showPopover();
    const { width, height } = el.getBoundingClientRect();
    const above = tip.rect.bottom + height + 10 > innerHeight;
    el.style.left = `${Math.max(6, Math.min(innerWidth - width - 6, tip.rect.left + tip.rect.width / 2 - width / 2))}px`;
    el.style.top = `${above ? tip.rect.top - height - 6 : tip.rect.bottom + 6}px`;
  }, [tip]);
  return tip && <div ref={ref} className="ui-tip" popover="manual" role="tooltip">{tip.text}{tip.keys && <Kbd>{tip.keys}</Kbd>}</div>;
}

const TOAST_ICON: Record<Toast["kind"], [IconType, string]> = {
  info: [Info, "--accent"], ok: [CheckCircle, "--ok"], error: [WarningCircle, "--danger"],
};

export function Toasts() {
  const toasts = useStore((s) => s.toasts);
  const dismiss = useStore((s) => s.dismissToast);
  return (
    <div className="ui-toasts" aria-live="polite">
      <AnimatePresence initial={false}>
        {toasts.map((x) => {
          const [Icon, color] = TOAST_ICON[x.kind];
          return (
            <motion.div key={x.id} layout className="ui-toast" role={x.kind === "error" ? "alert" : "status"}
              initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.15 } }}
              transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}>
              <span style={{ color: `var(${color})` }}><Icon size={16} weight="fill" aria-hidden /></span>
              <div><p>{x.message}</p>{x.hint && <p>{x.hint}</p>}</div>
              <IconButton icon={X} label={t("ui.close")} onClick={() => dismiss(x.id)} />
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
