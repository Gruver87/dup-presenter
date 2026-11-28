import { registerRoot } from "remotion";
import { ensureFontsLoaded } from "./fonts";
import { RemotionRoot } from "./Root";

ensureFontsLoaded();
registerRoot(RemotionRoot);
