<template>
  <div class="dispatch-cycle" data-dialog-field-search-label="付款周期">
    <el-select v-if="editable" :model-value="months || cycle.months" aria-label="付款周期"
      :disabled="disabled || cycle.locked" @change="emit('change',$event)">
      <el-option v-for="n in 12" :key="n" :value="n" :label="n+'个月付款'"/>
    </el-select>
    <span v-else>{{cycle.months}}个月付款</span>
    <el-popover v-if="cycle.units?.length" placement="left" trigger="click" :width="760"
      popper-style="max-width:calc(100vw - 32px)" title="结算单元详情">
      <template #reference><el-button link type="primary">{{cycle.is_parent?'查看结算单元（'+cycle.units.length+'）':'查看第'+cycle.units[0].number+'组（'+cycle.units[0].items.length+'单）'}}</el-button></template>
      <div style="max-height:min(560px,65vh);overflow:auto;overflow-wrap:anywhere">
        <p v-if="months && months!==cycle.months">以下为当前分组，保存后按新周期重新分组。</p>
        <section v-for="unit in cycle.units" :key="unit.key">
          <h4>第 {{unit.number}} 组 · {{unit.items.length}} 张子订单 · {{unit.issued?'已出对账单':'未出对账单'}}</h4>
          <slot name="actions" :unit="unit"/>
          <el-descriptions :column="2" border size="small">
            <template v-for="item in unit.items" :key="item.id">
              <el-descriptions-item :label="item.month">{{item.order_no}}</el-descriptions-item>
              <el-descriptions-item label="项目名称">{{item.project_name || '-'}}</el-descriptions-item>
            </template>
          </el-descriptions>
        </section>
      </div>
    </el-popover>
    <small v-else>尚无子订单</small>
    <small v-if="editable && cycle.locked">已有对账单，请先在对账窗口处理原单。</small>
    <small v-else-if="editable && !cycle.is_parent">修改周期将同步整张母订单。</small>
    <div v-if="summary">子单合计 {{money(summary.total)}} · 已付 {{money(summary.paid)}} · 未付 {{money(summary.unpaid)}}</div>
  </div>
</template>
<script setup>
defineProps({cycle:{type:Object,required:true},months:Number,editable:Boolean,disabled:Boolean,summary:Object})
const emit=defineEmits(['change'])
const money=values=>Object.entries(values||{}).map(([code,value])=>code+' '+value).join('、')||'0.00'
</script>
<style scoped>
.dispatch-cycle{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;line-height:1.6}
.dispatch-cycle .el-select{width:150px;max-width:100%}
.dispatch-cycle small{color:var(--el-text-color-secondary)}
</style>
