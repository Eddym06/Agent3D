/** Paneles de la derecha: lo que hace el montaje encendido, sus avisos y qué está unido con qué. */
import { ArrowClockwise, ArrowCounterClockwise, Lightning, Pause, Play, Plus, Power, Thermometer, Trash, Warning, WarningCircle, WifiHigh } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, MenuButton, Slider, Switch } from "../../ui";
import { controlLive, useLive } from "../motion/live";
import { drawLcd } from "./lcd";
import { ledColor, wireColor } from "./models";
import { addComponent, apply, freeId, setThermal, start, TRACK, useBench, useCircuit, useElectronics, useThermal } from "./state";
import type { BatteryState, BoardState, Catalog, Circuit, DeviceState, DriverState, LcdState, MotorState, PartState, SensorState, ServoState, StepperState, SolenoidState, EscState, RelayState, BuzzerState, RegulatorState, ChargerState, KeypadState, TypeSpec, Warn } from "./types";
import "./electronics.css";
import { digits, drawDots } from "./screens";

const nameOf = (c: Circuit, catalog: Catalog | null, id: string) => c.components[id]?.name || catalog?.[c.components[id]?.type ?? ""]?.name || id;

function Screen({ state, spec }: { state: LcdState; spec: TypeSpec }) {
  const ref = useRef<HTMLCanvasElement>(null), lcd = spec.lcd!, scale = 8;
  const key = JSON.stringify([state.cells, state.glyphs, state.backlight]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (ref.current) drawLcd(ref.current, state, lcd, scale); }, [key]);
  return <canvas ref={ref} className="elec-screen" width={lcd.view[0] * scale} height={lcd.view[1] * scale} role="img" aria-label={state.lines.filter(Boolean).join(" / ") || t("elec.blank")} />;
}

function Figures({ name, bad = "", rows }: { name: string; bad?: string; rows: [string, string, string][] }) {
  return (
    <li>
      <div><b>{name}</b><span data-warn={bad ? true : undefined}>{bad}</span></div>
      <dl>{rows.map(([label, value, unit]) => <div key={label}><dt>{t(label)}</dt><dd>{value} <small>{unit}</small></dd></div>)}</dl>
    </li>
  );
}

/** El mando giratorio se gira y se aprieta desde aquí, con la placa en marcha. */
function Knob({ id, state, name }: { id: string; state: SensorState; name: string }) {
  const at = state.position ?? 0, give = (props: Record<string, number>) => void apply({ components: { [id]: { props } } });
  return (
    <li>
      <div><b>{name}</b><span data-warn={state.powered ? undefined : true}>{state.powered ? "" : t("elec.noPower")}</span></div>
      <dl><div><dt>{t("elec.position")}</dt><dd>{num(at, 0)} <small>{t("elec.clicks")}</small></dd></div></dl>
      <IconButton icon={ArrowCounterClockwise} label={t("elec.turnLeft", { name })} onClick={() => give({ position: at - 1 })} />
      <IconButton icon={ArrowClockwise} label={t("elec.turnRight", { name })} onClick={() => give({ position: at + 1 })} />
      <Switch label={t("elec.press", { name })} checked={state.pressed ?? false} onChange={(on) => give({ pressed: on ? 1 : 0 })} />
    </li>
  );
}

function Keys({ id, state, name, keys }: { id: string; state: KeypadState; name: string; keys: string[] }) {
  const give = (key: number) => void apply({ components: { [id]: { props: { key } } } });
  return (
    <li>
      <div><b>{name}</b></div>
      <div role="group" aria-label={name} style={{ display: "grid", gridTemplateColumns: "repeat(4, 2.25rem)", justifyContent: "start", gap: "var(--space-1, 4px)" }}>
        {keys.map((k, i) => <button key={k} type="button" aria-pressed={state.key === i + 1} onClick={() => give(state.key === i + 1 ? 0 : i + 1)}>{k}</button>)}
      </div>
    </li>
  );
}

/** Lo que le pasa fuera a un módulo sencillo se pone aquí, y debajo sale lo que da cada pin. */
function Module({ id, state, spec, name }: { id: string; state: SensorState; spec: TypeSpec; name: string }) {
  const circuit = useCircuit();
  const give = (key: string, v: number) => void apply({ components: { [id]: { props: { [key]: v } } } });
  return (
    <li>
      <div><b>{name}</b><span data-warn={state.powered ? undefined : true}>{state.powered ? "" : t("elec.noPower")}</span></div>
      {Object.entries(spec.props).map(([key, p]) => {
        const now = Number(circuit.components[id]?.props[key] ?? p.default), label = `${name}: ${p.text}`;
        return p.min === 0 && p.max === 1 && !p.unit
          ? <Switch key={key} label={label} checked={now > 0.5} onChange={(on) => give(key, on ? 1 : 0)} />
          : <Slider key={key} label={label} value={now} min={p.min!} max={p.max!} format={(v) => `${num(v, 0)} ${p.unit}`} onCommit={(v) => give(key, v)} />;
      })}
      {state.powered && <dl>{Object.entries(state.outputs ?? {}).map(([pin, v]) => <div key={pin}><dt>{pin}</dt><dd>{num(v, spec.sensor!.outs!.find((o) => o.pin === pin)?.volts ? 2 : 0)} <small>{spec.sensor!.outs!.find((o) => o.pin === pin)?.volts ? "V" : ""}</small></dd></div>)}</dl>}
    </li>
  );
}

const DEVICES = new Set(["ds18b20", "bmp280", "sht31", "tcs34725", "ds3231", "vl53l0x", "ina219", "hx711", "ssd1306", "tm1637", "ws2812", "loadcell", "gps", "bluetooth", "rc522"]);
const FEW = 12;
const flows = (mA: number) => (Math.abs(mA) >= 1000 ? `${num(mA / 1000, 2)} A` : `${num(mA, Math.abs(mA) < 10 ? 2 : 0)} mA`);

/** Lo que enseña el programa, o lo que hay alrededor: cifras, ajustes y, si tiene, su pantalla. */
function Device({ id, state, spec, name }: { id: string; state: SensorState; spec: TypeSpec; name: string }) {
  const circuit = useCircuit();
  const give = (key: string, v: number | string) => void apply({ components: { [id]: { props: { [key]: v } } } });
  const rows: [string, string, string][] = [], add = (label: string, v: number | undefined | null, digits: number, unit: string) => { if (v !== undefined && v !== null) rows.push([label, num(v, digits), unit]); };
  add("elec.temp", state.temp, 1, "°C");
  add("elec.humidity", state.humidity, 0, "%");
  add("elec.pressure", state.hpa, 0, "hPa");
  add("elec.current", state.amps === undefined ? undefined : state.amps * 1000, 0, "mA");
  add("elec.volts", state.volts, 2, "V");
  add("elec.weight", state.mass_g, 0, "g");
  add("elec.counts", state.counts, 0, "");
  if (state.distance_mm !== undefined) rows.push(["elec.distance", state.distance_mm === null ? t("elec.nothing") : num(state.distance_mm / 10, 1), state.distance_mm === null ? "" : "cm"]);
  if (state.segs) rows.push(["elec.shows", state.on ? digits(state.segs) : "", ""]);
  if (state.received !== undefined) rows.push(["elec.received", state.received.slice(-60), ""]);
  return (
    <li>
      <div><b>{name}</b><span data-warn={state.powered ? undefined : true}>{state.powered ? "" : t("elec.noPower")}</span></div>
      {Object.entries(spec.props).filter(([key]) => key !== "address").map(([key, p]) => {
        const set = circuit.components[id]?.props[key] ?? p.default, label = `${name}: ${p.text}`;
        if (typeof p.default === "string") return <input key={key} className="ui-input" aria-label={label} placeholder={p.text} defaultValue={String(set)} onKeyDown={(e) => { if (e.key === "Enter") give(key, e.currentTarget.value); }} onBlur={(e) => { if (e.currentTarget.value !== String(set)) give(key, e.currentTarget.value); }} />;
        return p.min === 0 && p.max === 1 && !p.unit
          ? <Switch key={key} label={label} checked={Number(set) > 0.5} onChange={(on) => give(key, on ? 1 : 0)} />
          : <Slider key={key} label={label} value={Number(set)} min={p.min!} max={p.max!} format={(v) => `${num(v, p.max! - p.min! < 20 ? 2 : 0)} ${p.unit}`} onCommit={(v) => give(key, v)} />;
      })}
      {state.powered && rows.length > 0 && <dl>{rows.map(([label, value, unit]) => <div key={label}><dt>{t(label)}</dt><dd>{value} <small>{unit}</small></dd></div>)}</dl>}
      {state.powered && state.pixels !== undefined && <Dots state={state} name={name} />}
      {state.powered && state.colors && <div role="img" aria-label={name} style={{ display: "flex", flexWrap: "wrap", gap: 2 }}>{state.colors.map((c, i) => <span key={i} style={{ width: 12, height: 12, borderRadius: "50%", background: c, outline: "1px solid var(--line, #555)" }} />)}</div>}
    </li>
  );
}

function Dots({ state, name }: { state: SensorState; name: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => { if (ref.current) drawDots(ref.current, state, 2); }, [state.pixels, state.on, state.inverse]);
  return <canvas ref={ref} className="elec-screen" width={256} height={128} role="img" aria-label={name} />;
}

/** Las piezas sueltas, en una línea cada una: puede haber cientos. Los botones y potenciómetros se mueven desde aquí. */
function Loose({ ids, bench, circuit, catalog }: { ids: string[]; bench: Record<string, PartState>; circuit: Circuit; catalog: Catalog }) {
  const [all, setAll] = useState(false);
  if (!ids.length) return null;
  const value = (id: string, key: string) => Number(circuit.components[id]!.props[key] ?? catalog[circuit.components[id]!.type]!.props[key]?.default ?? 0);
  const give = (id: string, key: string, v: number) => void apply({ components: { [id]: { props: { [key]: v } } } });
  const rank = (id: string) => { const d = catalog[circuit.components[id]!.type]!.device; return d === "switch" || d === "potentiometer" ? 0 : d === "supply" ? 1 : d === "led" ? 2 : 3; };
  const sorted = [...ids].sort((a, b) => rank(a) - rank(b));
  return (
    <>
      <h3 className="elec-title">{t("elec.loose")}</h3>
      <ul className="elec-loose">
        {(all ? sorted : sorted.slice(0, FEW)).map((id) => {
          const s = bench[id] as DeviceState, c = circuit.components[id]!, spec = catalog[c.type]!, name = nameOf(circuit, catalog, id);
          return (
            <li key={id}>
              <b>{name}</b>
              {spec.device === "led" && <i className="elec-led" style={{ background: ledColor(c, spec), opacity: 0.15 + 0.85 * Math.min(Math.sqrt(s.light ?? 0), 1) }} aria-hidden />}
              {spec.device === "switch" && <Switch label={t("elec.closed", { name })} checked={value(id, "closed") > 0.5} onChange={(on) => give(id, "closed", on ? 1 : 0)} />}
              {spec.device === "potentiometer" && <Slider label={name} value={value(id, "position")} min={0} max={1} format={(v) => `${num(v * 100, 0)} %`} onCommit={(v) => give(id, "position", v)} />}
              <span data-warn={s.blown || (s.temp_C ?? 0) > 100 || undefined}>{s.blown ? t("elec.blown") : s.volts !== undefined ? `${num(s.volts, 2)} V · ${flows(s.current_mA ?? 0)}${(s.temp_C ?? 0) >= 30 ? ` · ${num(s.temp_C!, 0)} °C` : ""}` : ""}</span>
            </li>
          );
        })}
      </ul>
      {ids.length > FEW && <Button variant="ghost" onClick={() => setAll(!all)}>{all ? t("elec.less") : t("elec.more", { n: ids.length - FEW })}</Button>}
    </>
  );
}

function Row({ id, state, spec, name }: { id: string; state: PartState; spec: TypeSpec; name: string }) {
  if (spec.kind === "lcd") {
    const s = state as LcdState;
    return <li key={id}><div><b>{name}</b><span>{s.powered ? "" : t("elec.noPower")}</span></div><Screen state={s} spec={spec} /></li>;
  }
  if (spec.kind === "servo") {
    const s = state as ServoState, bad = !s.powered ? t("elec.noPower") : s.stalled ? t("elec.stalled") : !s.signal ? t("elec.noSignal") : "";
    return (
      <li key={id}>
        <div><b>{name}</b><span data-warn={bad ? true : undefined}>{bad}</span></div>
        <dl>
          <div><dt>{t("elec.angle")}</dt><dd>{num(s.angle_deg, 0)}°{s.goal_deg !== null && Math.abs(s.goal_deg - s.angle_deg) >= 1.5 && <small> → {num(s.goal_deg, 0)}°</small>}</dd></div>
          <div><dt>{t("elec.pulse")}</dt><dd>{s.pulse_us === null ? "–" : <>{num(s.pulse_us, 0)} <small>µs</small></>}</dd></div>
          <div><dt data-tip={t("elec.currentHint")}>{t("elec.current")}</dt><dd>{num(s.current_mA, 0)} <small>mA</small></dd></div>
        </dl>
      </li>
    );
  }
  if (spec.kind === "battery") {
    const s = state as BatteryState;
    return <Figures key={id} name={name} rows={[["elec.volts", num(s.volts, 2), "V"], ["elec.current", num(s.current_mA, 0), "mA"], ["elec.charge", num(s.charge_pct, 0), "%"]]} />;
  }
  if (spec.kind === "motor") {
    const s = state as MotorState;
    return <Figures key={id} name={name} bad={s.stalled ? t("elec.stalled") : !s.powered ? t("elec.noPower") : ""} rows={[["elec.speed", num(s.rpm, 0), t("elec.rpm")], ["elec.volts", num(s.volts, 1), "V"], ["elec.current", num(s.current_mA, 0), "mA"], ...(s.counts === undefined ? [] : [["elec.counts", num(s.counts, 0), ""] as [string, string, string]])]} />;
  }
  if (spec.kind === "stepper") {
    const s = state as StepperState;
    return <Figures key={id} name={name} bad={s.stalled ? t("elec.stalled") : ""} rows={[["elec.angle", num(s.angle_deg, 1), "°"], ["elec.steps", num(s.steps, 1), ""], ["elec.missed", num(s.missed, 0), ""]]} />;
  }
  if (spec.kind === "relay") {
    const s = state as RelayState;
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.pulled", s.engaged ? t("elec.yes") : t("elec.no"), ""], ["elec.current", num(s.current_mA, 0), "mA"]]} />;
  }
  if (spec.kind === "buzzer") {
    const s = state as BuzzerState;
    return <Figures key={id} name={name} bad="" rows={[["elec.tone", s.sounding ? num(s.hz, 0) : "0", "Hz"]]} />;
  }
  if (spec.kind === "regulator") {
    const s = state as RegulatorState;
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.volts", num(s.out_volts, 2), "V"], ["elec.current", num(s.current_mA, 0), "mA"]]} />;
  }
  if (spec.kind === "charger") {
    const s = state as ChargerState;
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.charging", s.charging ? t("elec.yes") : t("elec.no"), ""], ["elec.volts", num(s.battery_volts, 2), "V"], ["elec.current", num(s.current_mA, 0), "mA"]]} />;
  }
  if (spec.kind === "keypad") return <Keys key={id} id={id} name={name} keys={spec.keypad?.keys ?? []} state={state as KeypadState} />;
  if (spec.kind === "solenoid") {
    const s = state as SolenoidState;
    return <Figures key={id} name={name} bad="" rows={[["elec.volts", num(s.volts, 1), "V"], ["elec.current", num(s.current_mA, 0), "mA"], ["elec.pulled", s.engaged ? t("elec.yes") : t("elec.no"), ""]]} />;
  }
  if (spec.kind === "esc") {
    const s = state as EscState;
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.throttle", num(s.throttle * 100, 0), "%"], ["elec.armed", s.armed ? t("elec.yes") : t("elec.no"), ""], ["elec.current", num(s.current_mA, 0), "mA"]]} />;
  }
  if (spec.kind === "stepdriver") {
    const s = state as DriverState;
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.volts", num(s.volts, 1), "V"], ["elec.current", num((s as unknown as { current_mA: number }).current_mA, 0), "mA"]]} />;
  }
  if (spec.kind === "driver") {
    const s = state as DriverState, used = Math.max(0, ...Object.values(s.outputs_mA).map(Math.abs));
    return <Figures key={id} name={name} bad={s.powered ? "" : t("elec.noPower")} rows={[["elec.volts", num(s.volts, 1), "V"], ["elec.logic", num(s.logic_volts, 1), "V"], ["elec.current", num(used, 0), "mA"]]} />;
  }
  if (spec.kind === "sensor" && spec.sensor?.device === "knob") return <Knob key={id} id={id} state={state as SensorState} name={name} />;
  if (spec.kind === "sensor" && spec.sensor?.device === "module") return <Module key={id} id={id} state={state as SensorState} spec={spec} name={name} />;
  if (spec.kind === "sensor" && DEVICES.has(spec.sensor?.device ?? "")) return <Device key={id} id={id} state={state as SensorState} spec={spec} name={name} />;
  if (spec.kind === "sensor") {
    const s = state as SensorState, yes = (v: boolean) => t(v ? "elec.yes" : "elec.no"), xyz = (v: number[]) => v.map((x) => num(x, 1)).join(" · ");
    const rows: [string, string, string][] = [];
    if (s.distance_mm !== undefined) rows.push(["elec.distance", s.distance_mm === null ? t("elec.nothing") : num(s.distance_mm / 10, 1), s.distance_mm === null ? "" : "cm"]);
    if (s.nearest_mm !== undefined) rows.push(["elec.nearest", s.nearest_mm === null ? t("elec.nothing") : num(s.nearest_mm / 10, 1), s.nearest_mm === null ? "" : `cm, ${num(s.nearest_deg ?? 0, 0)}°`]);
    if (s.detected !== undefined) rows.push(["elec.detected", yes(s.detected), ""]);
    if (s.pressed !== undefined) rows.push(["elec.pressed", yes(s.pressed), ""]);
    if (s.temp_C !== undefined) rows.push(["elec.temp", num(s.temp_C, 1), "°C"], ["elec.humidity", num(s.humidity_pct ?? 0, 0), "%"]);
    if (s.lux !== undefined) rows.push(["elec.light", num(s.lux, 0), "lx"]);
    if (s.dark !== undefined) rows.push(["elec.dark", yes(s.dark), ""]);
    if (s.out_V !== undefined) rows.push(["elec.reads", num(s.out_V, 2), "V"]);
    if (s.accel_g) rows.push(["elec.accel", xyz(s.accel_g), "g"], ["elec.gyro", xyz(s.gyro_dps ?? []), "°/s"]);
    return <Figures key={id} name={name} bad={!s.powered ? t("elec.noPower") : s.reaches_program === false ? t("elec.unheard") : ""} rows={s.powered ? rows : []} />;
  }
  const s = state as BoardState;
  return <li key={id}><div><b>{name}</b><span data-warn={s.powered ? undefined : true}>{s.powered ? t("elec.running") : t("elec.noPower")}</span></div>
    {s.wifi?.url && <a className="elec-web" href={s.wifi.url} target="_blank" rel="noreferrer noopener" title={t("elec.wifiTip", { net: s.wifi.network ?? "" })}><WifiHigh size={14} aria-hidden />{t("elec.openPage")}</a>}
    {s.bluetooth !== undefined && <small>{t("elec.bluetooth", { name: s.bluetooth || "?" })}</small>}
    {s.wifi?.refused && <small className="muted">{t("elec.refused", { where: s.wifi.refused.join(", ") })}</small>}
  </li>;
}

function Warnings({ items }: { items: Warn[] }) {
  const [all, setAll] = useState(false), few = 3;
  return (
  <>
  <ul className="elec-warnings">{(all ? items : items.slice(0, few)).map((w, i) => (
    <li key={i} data-level={w.level}>{w.level === "error" ? <WarningCircle size={14} aria-hidden /> : <Warning size={14} aria-hidden />}<span>{w.text} <em>{w.fix}</em></span></li>
  ))}</ul>
  {items.length > few && <Button variant="ghost" onClick={() => setAll(!all)}>{all ? t("elec.less") : t("elec.more", { n: items.length - few })}</Button>}
  </>
  );
}

export function RunPanel() {
  const circuit = useCircuit(), { catalog, warnings, starting } = useElectronics(), bench = useBench();
  const { state, paused, rate } = useLive(), thermal = useThermal();
  if (!Object.keys(circuit.components).length) {
    return <Empty title={t("elec.empty")}><p>{t("elec.emptyHint")}</p><Add label={t("elec.add")} /></Empty>;
  }
  if (!bench) return (
    <>
      {warnings.length > 0 && <Warnings items={warnings} />}
      <Button variant="primary" icon={Lightning} busy={starting} onClick={() => void start()}>{t(starting ? "elec.starting" : "elec.start")}</Button>
      <p className="muted">{t("elec.startHint")}</p>
    </>
  );
  const stale = Object.values(bench.components).some((c) => "stale" in c && c.stale);
  return (
    <>
      <div className="motion-live elec-live" data-paused={paused || undefined}>
        <i aria-hidden /><strong role="status">{t(paused ? "motion.live.paused" : "elec.on")}</strong><time>{num(state?.time_s ?? 0, 1)} s</time>
        <IconButton icon={paused ? Play : Pause} label={t(paused ? "motion.live.resume" : "motion.live.pause")} keys={t("shell.keySpace")} onClick={() => void controlLive(paused ? "resume" : "pause")} />
        {Object.values(bench.components).some((s) => "power_mW" in s) && <IconButton icon={Thermometer} label={t("elec.thermal")} pressed={thermal} onClick={() => setThermal(!thermal)} />}
        <IconButton icon={ArrowCounterClockwise} label={t("elec.reset")} onClick={() => void controlLive("reset")} />
        <IconButton icon={Power} label={t("elec.stop")} onClick={() => void controlLive("stop")} />
      </div>
      {bench.fault && <p className="motion-warn" role="alert">{t("elec.fault", { why: bench.fault })}</p>}
      {state?.broken && <p className="motion-warn" role="alert">{state.broken}</p>}
      {!paused && rate < 0.9 && <p className="motion-warn">{t("elec.slow", { n: num(rate * 100, 0) })}</p>}
      {stale && <div className="elec-stale"><p>{t("elec.staleRun")}</p><Button busy={starting} onClick={() => void start()}>{t("elec.restart")}</Button></div>}
      {bench.warnings.length > 0 && <Warnings items={bench.warnings} />}
      <ul className="elec-states">
        {Object.entries(bench.components).map(([id, s]) => {
          const spec = catalog?.[circuit.components[id]?.type ?? ""];
          return spec && spec.kind !== "device" && <Row key={id} id={id} state={s} spec={spec} name={nameOf(circuit, catalog, id)} />;
        })}
      </ul>
      {catalog && <Loose ids={Object.keys(bench.components).filter((id) => catalog[circuit.components[id]?.type ?? ""]?.kind === "device")} bench={bench.components} circuit={circuit} catalog={catalog} />}
      <p className="muted">{t("elec.estimate")}</p>
    </>
  );
}

function Add({ label }: { label?: string }) {
  const catalog = useElectronics((s) => s.catalog);
  return <MenuButton icon={Plus} aria-label={t("elec.add")} items={Object.entries(catalog ?? {}).map(([type, s]) => ({ label: s.name, run: () => void addComponent(type) }))}>{label}</MenuButton>;
}
export const CircuitActions = () => <Add />;

function Pins({ id, label, value, onChange, circuit, catalog }: { id: string; label: string; value: string; onChange: (v: string) => void; circuit: Circuit; catalog: Catalog }) {
  return (
    <select id={id} className="ui-input" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("elec.pin")}</option>
      {Object.entries(circuit.components).map(([cid, c]) => (
        <optgroup key={cid} label={nameOf(circuit, catalog, cid)}>
          {Object.entries(catalog[c.type]?.pins ?? {}).filter(([, p]) => p.role !== "none" || catalog[c.type]?.kind === "device").map(([pin]) => <option key={pin} value={`${cid}.${pin}`}>{cid}.{pin}</option>)}
        </optgroup>
      ))}
    </select>
  );
}

function ComponentRow({ id, circuit, catalog }: { id: string; circuit: Circuit; catalog: Catalog }) {
  const c = circuit.components[id]!, spec = catalog[c.type], joints = useStore((s) => s.document?.joints) ?? {}, [open, setOpen] = useState(false);
  if (!spec) return null;
  const movable = Object.values(joints).filter((j) => j.type === "revolute" || j.type === "slider"), d = c.drives;
  return (
    <li>
      <details onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary><b>{nameOf(circuit, catalog, id)}</b><code>{id}</code></summary>
        {open && <>
        {["servo", "motor", "stepper", "brushless", "solenoid"].includes(spec.kind) && (
          <Field label={t("elec.moves")}>{(fid) => (
            <select id={fid} className="ui-input" value={d?.joint ?? ""} onChange={(e) => void apply({ components: { [id]: { drives: e.target.value ? { joint: e.target.value, scale: d?.scale ?? 1, offset: d?.offset ?? 0 } : null } } })}>
              <option value="">{t("elec.movesNothing")}</option>{movable.map((j) => <option key={j.id} value={j.id}>{j.name}</option>)}
            </select>
          )}</Field>
        )}
        {Object.entries(spec.props).filter(([, p]) => p.options).map(([key, p]) => (
          <Field key={key} label={p.text}>{(fid) => (
            <select id={fid} className="ui-input" value={String(c.props[key] ?? p.default)} onChange={(e) => void apply({ components: { [id]: { props: { [key]: e.target.value } } } })}>
              {p.options!.map((o) => <option key={o} value={o}>{t(`elec.option.${o}`)}</option>)}
            </select>
          )}</Field>
        ))}
        <h4>{t("elec.figures")}</h4>
        <ul className="elec-figures">{spec.figures.map((f) => <li key={f.what}>{f.what}: {f.value}. {f.source ? <a href={f.source} target="_blank" rel="noreferrer">{t("elec.source")}</a> : <em>{t("elec.assumed")}</em>}</li>)}</ul>
        <Button variant="ghost" icon={Trash} onClick={() => void apply({ remove: [id] })}>{t("elec.remove")}</Button>
        </>}
      </details>
    </li>
  );
}

export function CircuitPanel() {
  const circuit = useCircuit(), catalog = useElectronics((s) => s.catalog), [from, setFrom] = useState(""), [to, setTo] = useState("");
  if (!catalog) return <p className="muted">{t("shell.working")}</p>;
  const tracks = Object.values(circuit.wires).filter((w) => w.kind === TRACK).length;
  const join = () => { void apply({ wires: { [freeId("w1", circuit.wires)]: { from, to } } }).then(() => { setFrom(""); setTo(""); }); };
  return (
    <>
      <ul className="elec-parts">{Object.keys(circuit.components).map((id) => <ComponentRow key={id} id={id} circuit={circuit} catalog={catalog} />)}</ul>
      <h3 className="elec-title">{t("elec.wires")}</h3>
      <ul className="elec-wires">{Object.entries(circuit.wires).filter(([, w]) => w.kind !== TRACK).map(([id, w]) => (
        <li key={id}><i style={{ background: wireColor(w.color) }} aria-hidden /><code>{w.from}</code><code>{w.to}</code>
          <IconButton icon={Trash} size={14} label={t("elec.unplug", { a: w.from, b: w.to })} onClick={() => void apply({ remove: [id] })} /></li>
      ))}</ul>
      {tracks > 0 && <p className="muted">{t("elec.tracks", { n: tracks })}</p>}
      <div className="elec-join">
        <Pins id="elec-from" label={t("elec.from")} value={from} onChange={setFrom} circuit={circuit} catalog={catalog} />
        <Pins id="elec-to" label={t("elec.to")} value={to} onChange={setTo} circuit={circuit} catalog={catalog} />
        <Button disabled={!from || !to || from === to} onClick={join}>{t("elec.join")}</Button>
      </div>
    </>
  );
}
