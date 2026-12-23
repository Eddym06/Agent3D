import { ArrowClockwise, ArrowsHorizontal, ArrowsOutCardinal, Cylinder, GlobeSimple, LinkSimple, Path } from "@phosphor-icons/react";
import type { Joint } from "../../core/contract.gen";
import type { IconType } from "../../ui";

export const TYPES: Joint["type"][] = ["revolute", "slider", "fixed", "cylindrical", "pin_slot", "planar", "ball"];
export const TYPE_ICON: Record<Joint["type"], IconType> = {
  fixed: LinkSimple, revolute: ArrowClockwise, slider: ArrowsHorizontal, cylindrical: Cylinder, pin_slot: Path, planar: ArrowsOutCardinal, ball: GlobeSimple,
};
