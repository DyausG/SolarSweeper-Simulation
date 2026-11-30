"""Evaluate imported physical stop measurements; empty/invalid data never passes."""
from pathlib import Path
import csv,json,math,sys

FAULT_CASES={'physical_estop','hard_limit_LH1','hard_limit_LH2','hard_limit_RH1','hard_limit_RH2','external_watchdog','lease_expiry','usb_loss','pi_power_loss','brownout'}
def evaluate(v):
    try:
        f=lambda k:float(v[k]);travel=abs(f('x_rest_mm')-f('x_fault_mm'));u=f('u_position_mm');ut=f('u_time_us')
        numbers=[travel,u,ut,f('t_coil_interrupt_us'),f('t_K1_open_us'),f('t_last_WDI_us'),f('peak_VM_V'),f('peak_Qdrain_V'),f('opto_reverse_peak_V'),f('rail_decay_to_1V_ms')]
        if not all(math.isfinite(x) for x in numbers) or u<0 or ut<0:raise ValueError('nonfinite/negative uncertainty')
        if f('rail_decay_to_1V_ms')<0:raise ValueError('negative rail decay')
        if v['fault'] not in FAULT_CASES:raise ValueError('unknown fault case')
        if not all(str(v[k]).strip() for k in ['run_id','asbuilt_revision','raw_evidence']):raise ValueError('missing run/evidence identity')
        tests={'stop_margin':travel+u+10<35,'relay_delay':0<=f('t_K1_open_us')-f('t_coil_interrupt_us') and f('t_K1_open_us')-f('t_coil_interrupt_us')+ut<=20000,'VM':0<=f('peak_VM_V')<26,'Qdrain':0<=f('peak_Qdrain_V')<=27,'opto_reverse':0<=f('opto_reverse_peak_V')<=1,'rail_decay':0<=f('rail_decay_to_1V_ms')+ut/1000<=1000,'no_restart':v['automatic_restart'].lower()=='false','reference_invalid':v['reference_invalidated'].lower()=='true','traceable':bool(v['asbuilt_revision'] and v['raw_evidence'])}
        if v['fault']=='external_watchdog':tests['watchdog_delay']=0<=f('t_coil_interrupt_us')-f('t_last_WDI_us') and f('t_coil_interrupt_us')-f('t_last_WDI_us')+ut<=230000
        if v['synthetic'].lower() not in ['true','false']:raise ValueError('synthetic flag required')
        return {'run_id':v['run_id'],'synthetic':v['synthetic'].lower()=='true','travel_mm':travel,'remaining_margin_mm':35-travel-u-10,'checks':tests,'pass':all(tests.values())}
    except (KeyError,ValueError,TypeError) as e:return {'run_id':v.get('run_id'),'pass':False,'error':'INCOMPLETE_OR_INVALID_MEASUREMENT:'+str(e)}
def self_test():
    v=dict(run_id='SYNTHETIC_ORACLE_TEST',fault='external_watchdog',synthetic='true',x_fault_mm='0',x_rest_mm='20',u_position_mm='1',u_time_us='100',t_coil_interrupt_us='229000',t_K1_open_us='248000',t_last_WDI_us='0',peak_VM_V='25',peak_Qdrain_V='26',opto_reverse_peak_V='.7',rail_decay_to_1V_ms='900',automatic_restart='false',reference_invalidated='true',asbuilt_revision='SIMULATION',raw_evidence='synthetic-test-only')
    assert evaluate(v)['pass']
    for k,value in [('x_rest_mm','24'),('peak_VM_V','26'),('t_K1_open_us','250001'),('automatic_restart','true'),('u_position_mm','NaN'),('rail_decay_to_1V_ms','-.05'),('fault','watchdog_typo'),('run_id',' '),('raw_evidence','')]:
        bad=v.copy();bad[k]=value;assert not evaluate(bad)['pass'],k
    assert not evaluate({})['pass']
    return {'scope':'SYNTHETIC_ORACLE_BOUNDARY_TESTS_ONLY','physical_runs':0,'checks':'valid synthetic + strict margin/voltage/timing/restart/nonfinite/negative-decay/fault-case/identity/traceability/empty rejection'}
if __name__=='__main__':
    if len(sys.argv)>1:
        data_path=Path(sys.argv[1]).resolve()
        with data_path.open(encoding='utf-8-sig',newline='') as f:source=list(csv.DictReader(f))
        out=[evaluate(v) for v in source]
        for v,result in zip(source,out):
            if v.get('synthetic','').lower()=='false':
                result['raw_evidence_present']=(data_path.parent/v.get('raw_evidence','')).is_file()
                result['pass']=result['pass'] and result['raw_evidence_present']
        report={'scope':'IMPORTED_MEASUREMENTS_NOT_ACQUISITION','rows':len(out),'results':out,'physical_rows':sum(not v.get('synthetic',True) for v in out),'pass':bool(out) and all(v['pass'] for v in out)}
        print(json.dumps(report,indent=2));sys.exit(0 if report['pass'] else 1)
    print(json.dumps(self_test()))
