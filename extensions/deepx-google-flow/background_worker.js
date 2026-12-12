// DeepX Google Flow Studio — AntiGem plugin worker. All logic lives in flow_mcp_router.js.
import { configureDeepX, deepxExecute, mcpListener } from './flow_mcp_router.js';
configureDeepX({ pluginId: 'deepx-google-flow', version: '1.2.8' });
chrome.runtime.onMessage.addListener(mcpListener(deepxExecute));
