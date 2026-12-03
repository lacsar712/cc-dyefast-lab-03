/* 色牢度染厂台 · pads */
(function () {
  DF.bindPage({
    active: 'pads',
    apiBase: '/api/pads',
    preferredKeys: ['id', 'run_no', 'lot_no', 'recipe_no', 'speed_mpm', 'status', 'note'],
    formMap: {
      speed_mpm: (v) => Number(v),
    },
    afterRefresh: (data) => {
      // 落布灯与在机列表分开：列表看 pad_run 详情，灯只认已落布为可测绿
      DF.renderReadyLights('wash-ready-lights', (data.page && data.page.wash_ready_lights) || []);
    },
  });
})();
