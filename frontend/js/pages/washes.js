/* 色牢度染厂台 · washes */
(function () {
  DF.bindPage({
    active: 'washes',
    apiBase: '/api/washes',
    preferredKeys: ['id', 'test_no', 'lot_no', 'grade', 'status', 'note'],
    formMap: {
      grade: (v) => Number(v),
    },
    preSubmit: async (body) => {
      // 开测前先看轧染落布灯；轧染中直接拦下，拒因停在皂洗席 flash 条
      const lot = String(body.lot_no || "").trim();
      if (!lot) return false;
      try {
        const light = await DF.api("GET", `/api/pads/wash-gate/${encodeURIComponent(lot)}`);
        if (!light.ok) {
          DF.flash(`皂洗开测被拒：${light.reason || "轧染未落布"}`, true);
          return true; // 阻断提交
        }
      } catch (ex) {
        DF.flash(`开测闸口核对失败：${ex.message || ex}（后端写口仍会裁决）`, true);
      }
      return false;
    },
  });
})();
