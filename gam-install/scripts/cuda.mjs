import { setTimeout as sleep } from 'node:timers/promises';

// Only status reads may be retried without a receipt. Each prepare request starts one stage.
export async function prepareCuda(host, cli, { source: requested, launch, command } = {}, wait = sleep) {
  const result = { ready: false, sources: {} };
  const startup = Date.now() + 60000;
  const deadline = Date.now() + 30 * 60000;
  try {
    let receipt = host.model(cli, 'status');
    while (launch && !receipt.ok && ['UI_NOT_RUNNING', 'CONTROL_UNAVAILABLE'].includes(receipt.error?.code)
           && Date.now() < startup) {
      await wait(2000);
      receipt = host.model(cli, 'status');
    }
    let stage;
    while (Date.now() < deadline) {
      if (!receipt.ok) return { ...result, state: 'unavailable', error: receipt.error?.code };
      const data = receipt.data;
      if (data?.platform !== 'win32' || data.model?.model !== 'birefnet-lite-onnx' || !data.device?.state) {
        throw new Error('Unexpected Windows BiRefNet status');
      }
      result.device = data.device;
      if (data.device.state !== 'compatible') return { ...result, state: 'skipped' };
      result.modelPhase = data.model.phase;
      result.cudaPhase = data.cuda?.phase;
      if (data.ready === true && result.modelPhase === 'ready' && result.cudaPhase === 'ready' && data.cuda.gpu_ready === true) {
        return { ...result, state: 'ready', ready: true };
      }

      const next = result.modelPhase === 'ready' ? 'cuda' : 'model';
      const { phase, error } = data[next];
      if (phase === 'paused' && command !== 'cuda') return { ...result, state: 'paused' };
      const active = ['downloading', 'verifying', 'initializing'].includes(phase);
      if (!active && !['needs_download', 'failed', 'paused'].includes(phase)) {
        throw new Error('Unexpected ' + next + ' phase: ' + phase);
      }
      // Existing weights can report initializing before the first load is requested.
      if (stage !== next && (!active || (next === 'model' && phase === 'initializing'))) {
        result.sources[next] = requested ?? host.cudaSource();
      } else if (phase === 'failed' && !requested && result.sources[next] === 'huawei'
                 && ['MODEL_DOWNLOAD_FAILED', 'GPU_DOWNLOAD_FAILED'].includes(error?.code)) {
        result.sources[next] = 'pypi';
      } else if (active) {
        stage = next;
        await wait(5000);
        receipt = host.model(cli, 'status');
        continue;
      } else {
        return { ...result, state: phase, error: error?.code };
      }
      stage = next;
      console.error('Preparing GAM ' + stage + ' with source ' + result.sources[stage]);
      receipt = host.model(cli, 'prepare', result.sources[stage]);
    }
    return { ...result, state: 'timeout' };
  } catch (error) {
    return { ...result, state: 'unavailable', error: error.message };
  }
}
