import { ArrowCounterClockwise, ArrowRight, Crosshair, Plus, Trash, X } from "@phosphor-icons/react";
import { useEffect, useId, useRef, useState } from "react";
import { Plane, Raycaster, Vector2, Vector3 } from "three";
import { call, run } from "../../../core/api";
import { t } from "../../../core/i18n";
import { getScene } from "../../../core/scene";
import { Button, IconButton } from "../../../ui";
import { getLocale } from "../locale";
import { useDemo } from "./state";
import type { DemoActor, DemoData } from "./types";

interface Item { model: string; category: string; name: string; actor: boolean; sits: boolean; size: number[] }
type Change = { add: { model: string } } | { remove: string } | { move: { id: string; position?: number[]; behavior?: string; rotation?: number } };
type Selection = { id: string; model: string; position: number[]; behavior?: DemoActor["behavior"] };
const clean = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function frame(item: Selection, entry: Item) {
  const [x, y, z] = item.position as [number, number, number], [w, depth, h] = entry.size as [number, number, number];
  const k = Math.max(220, w * 1.26, depth * 1.31, h * 2.01);
  void getScene()?.flyTo({
    position: [x + k * 0.24, y - k, z + h * 0.52 + k * 0.4],
    target: [x, y, z + h * 0.45], up: [0, 0, 1], fov: 39, projection: "perspective",
  }, 450);
}

export function Catalog({ data, did }: { data: DemoData; did: string }) {
  const [items, setItems] = useState<Item[]>([]), [images, setImages] = useState<Map<string, string>>(new Map());
  const [opened, setOpened] = useState(false), [query, setQuery] = useState(""), [tab, setTab] = useState<"add" | "edit">("add");
  const [chosen, setChosen] = useState(""), [moving, setMoving] = useState(false), [saving, setSaving] = useState(false);
  const [error, setError] = useState(""), [announce, setAnnounce] = useState("");
  const panel = useRef<HTMLDivElement>(null), id = useId(), busy = useDemo((v) => v.busy), language = getLocale();
  const picked: Selection[] = [...data.props, ...(data.actors ?? [])].filter((v) => items.some((i) => v.model === i.model));
  const current = picked.find((p) => p.id === chosen), model = items.find((v) => v.model === current?.model);
  const category = (row: Item) => row.actor ? "cast" : row.category;
  const groups = ["cast", ...new Set(items.filter((v) => !v.actor).map((v) => v.category))];
  const match = (item: Item) => clean(item.name + " " + t("demo.category." + item.category) + " " + t("demo.category." + category(item))).includes(clean(query.trim()));
  useEffect(() => {
    if (!opened) return;
    let left = false;
    void run<{ catalog: Item[] }>("scenes.demo_get", { catalog: true, demo: did, language }).then(async (r) => {
      if (left || !r) return;
      setItems(r.catalog);
      const { previews } = await import("../library/preview");
      const pics = await previews(r.catalog, (some) => { if (!left) setImages(some); });
      if (!left) setImages(pics);
    }).catch(() => { if (!left) setError(t("demo.previewError")); });
    return () => { left = true; };
  }, [opened, language, did]);

  async function edit(change: Change) {
    if (busy || saving) return;
    setSaving(true);
    setError("");
    try {
      const r = await call<{ affected: string }>("scenes.demo_edit", { demo: did, ...change }, { quiet: true });
      setChosen("remove" in change ? "" : r.result.affected);
      if ("add" in change) requestAnimationFrame(() => panel.current?.querySelector<HTMLElement>(".demo-row[aria-pressed=true]")?.scrollIntoView({ block: "nearest" }));
      setAnnounce(t("remove" in change ? "demo.removed" : "move" in change ? "demo.moved" : "demo.added"));
      setMoving(false);
      setTab("edit");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("demo.failed"));
    } finally { setSaving(false); }
  }

  useEffect(() => {
    if (!moving || !current) return;
    const scene = getScene();
    if (!scene) return;
    const canvas = scene.three.canvas, [x, y, z] = current.position as [number, number, number];
    const start = (e: PointerEvent) => {
      if (e.button !== 0 || !(e.target instanceof Element) || !canvas.parentElement?.contains(e.target)) return;
      e.stopImmediatePropagation();
      e.preventDefault();
      const bounds = canvas.getBoundingClientRect(), ray = new Raycaster();
      ray.setFromCamera(new Vector2((e.clientX - bounds.left) / bounds.width * 2 - 1, 1 - 2 * (e.clientY - bounds.top) / bounds.height), scene.three.camera);
      const p = ray.ray.intersectPlane(new Plane(new Vector3(0, 0, 1), -z), new Vector3());
      if (p) void edit({ move: { id: current.id, position: [Math.round(p.x), Math.round(p.y), z] } });
    };
    const key = (e: KeyboardEvent) => {
      const n = e.shiftKey ? 100 : 30;
      if (e.key === "Escape") setMoving(false);
      else if (e.key.startsWith("Arrow")) void edit({ move: { id: current.id, position: [
        x + (e.key === "ArrowLeft" ? -n : e.key === "ArrowRight" ? n : 0),
        y + (e.key === "ArrowDown" ? -n : e.key === "ArrowUp" ? n : 0), z,
      ] } });
      else return;
      e.stopImmediatePropagation();
      e.preventDefault();
    };
    window.addEventListener("pointerdown", start, true);
    window.addEventListener("keydown", key, true);
    return () => {
      window.removeEventListener("pointerdown", start, true);
      window.removeEventListener("keydown", key, true);
    };
  }, [moving, chosen, busy, saving, data]);

  return <>
    <Button icon={Plus} aria-haspopup="dialog" {...{ popoverTarget: id }}>{t("demo.add")}</Button>
    <div id={id} ref={panel} popover="auto" className="demo-catalog" role="dialog" aria-label={t("demo.add")}
      onBeforeToggle={(ev) => {
        const open = ev.newState === "open";
        setOpened(open);
        setMoving(false);
        setError("");
        if (open) {
          setTab("add");
          setQuery("");
          setAnnounce("");
          requestAnimationFrame(() => panel.current?.querySelector("input")?.focus());
        }
      }}>
      <div className="demo-catalog-top">
        <button type="button" aria-pressed={tab === "add"} onClick={() => { setTab("add"); setMoving(false); }}>{t("demo.add")}</button>
        <button type="button" aria-pressed={tab === "edit"} onClick={() => setTab("edit")}>{t("demo.inPlace")} ({picked.length})</button>
        <IconButton icon={X} label={t("demo.exit")} onClick={() => panel.current?.hidePopover()} />
      </div>
      {tab === "add" ? <>
        <input type="search" aria-label={t("demo.search")} placeholder={t("demo.search")} value={query} onChange={(event) => setQuery(event.target.value)} />
        <div className="demo-shelf">
          {groups.map((key) => {
            const rows = items.filter((v) => category(v) === key && match(v));
            return rows.length > 0 && <section key={key}>
              <h3>{t("demo.category." + key)}</h3>
              <div className="demo-grid">{rows.map((row) => <button type="button" key={row.model} disabled={busy || saving}
                onClick={() => void edit({ add: { model: row.model } })}>
                {images.has(row.model) ? <img src={images.get(row.model)} alt="" /> : <span className="demo-blank" />}
                <span>{row.name}</span>
              </button>)}</div>
            </section>;
          })}
          {items.length > 0 && !items.some(match) && <p>{t("demo.empty")}</p>}
        </div>
      </> : <>
        <div className="demo-shelf">
          {picked.map((p) => {
            const info = items.find((v) => v.model === p.model)!;
            return <button key={p.id} className="demo-row" type="button" aria-pressed={p.id === chosen}
              onClick={() => { setChosen(p.id); setMoving(false); setError(""); frame(p, info); }}>
              {images.has(p.model) && <img src={images.get(p.model)} alt="" />}
              <span>{info.name}<small>{p.id}</small></span><Crosshair size={16} />
            </button>;
          })}
        </div>
        {current && model && <div className="demo-edit">
          <Button disabled={busy || saving} icon={Crosshair} onClick={() => frame(current, model)}>{t("demo.find")}</Button>
          <Button disabled={busy || saving} icon={ArrowRight} aria-pressed={moving} onClick={() => setMoving(!moving)}>{t("demo.move")}</Button>
          <IconButton disabled={busy || saving} icon={Trash} label={t("demo.remove")} onClick={() => void edit({ remove: current.id })} />
          {model.actor && <select value={current.behavior} aria-label={t("demo.behavior")} onChange={(e) => void edit({ move: { id: current.id, behavior: e.target.value } })}>
            {["wander", "stay", ...(model.sits ? ["sit"] : [])].map((v) => <option value={v} key={v}>{t("demo." + v)}</option>)}
          </select>}
          {moving && <p role="status">{t("demo.point")}</p>}
        </div>}
      </>}
      {error && <p role="alert">{error}</p>}
      <div className="demo-catalog-foot"><span role="status">{announce}</span>
        <Button disabled={busy || saving || !announce} icon={ArrowCounterClockwise} onClick={() => {
          void run("project.undo").then(() => { setAnnounce(""); setChosen(""); setMoving(false); });
        }}>{t("demo.undo")}</Button>
      </div>
    </div>
  </>;
}
