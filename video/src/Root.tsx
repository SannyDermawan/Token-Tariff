import "@fontsource/instrument-serif/400.css";
import "@fontsource/instrument-serif/400-italic.css";
import "@fontsource/tasa-orbiter/800.css";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import { Composition } from "remotion";
import { Demo, SECONDS } from "./Demo.tsx";

export const Root = () => <Composition id="Demo" component={Demo} fps={30} width={1920} height={1080} durationInFrames={SECONDS * 30} />;
