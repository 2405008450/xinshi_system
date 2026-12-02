import api from './index'
export const getTemporaryShift=(day,config={})=>api.get('/attendance/temporary-shift',{...config,params:{day}})
export const saveTemporaryShift=data=>api.post('/attendance/temporary-shift',data,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const exportAttendance=params=>api.get('/attendance/export',{params,paramsSerializer:{indexes:null},responseType:'blob',timeout:120000})
import {chatClientType} from '@/utils/chatDevice'
export const getTodayAttendance=(config={})=>api.get('/attendance/today',config)
export const checkIn=data=>api.post('/attendance/check-in',data,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const checkOut=data=>api.post('/attendance/check-out',data, {headers:{'X-Client-Type':chatClientType(navigator)}})
export const getAttendanceReport=(params,admin=false,config={})=>api.get(admin?'/attendance/report':'/attendance/mine',{...config,params})
export const previewAttendanceLeave=(data,config={})=>api.post('/attendance/leave/preview',data,config)
export const submitAttendanceLeave=data=>api.post('/attendance/leave',data,{timeout:90000})

export const getHomeOffice=(requested_date,config={})=>api.get('/attendance/home-office',{...config,params:{requested_date}})
export const applyHomeOfficeQualification=data=>api.post('/attendance/home-office/qualification',data)
export const applyHomeOffice=data=>api.post('/attendance/home-office/apply',data)
export const getCompanyHomeOffice=()=>api.get('/attendance/home-office/company')

export const saveHomeOfficeUsage=data=>api.put('/attendance/home-office/usage',data)
export const getHomeOfficeRestrictions=config=>api.get('/attendance/home-office/restrictions',config)
export const saveHomeOfficeRestriction=(userId,restricted)=>api.put(`/attendance/home-office/restrictions/${userId}`,{restricted})
export const saveHomeOfficeQuotaReduction=(userId,data)=>api.put(`/attendance/home-office/quota-reductions/${userId}`,data)

export const getDelayStartApplications=()=>api.get('/attendance/delay-start')
export const applyDelayStart=data=>api.post('/attendance/delay-start',data,{timeout:90000})
export const getAttendancePolicy=(year,admin=false,config={})=>api.get(admin?'/attendance/policy/company':'/attendance/policy',{...config,params:{year}})
export const applyCompTime=data=>api.post('/attendance/comp-time',data,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const cancelCompTime=id=>api.post(`/attendance/comp-time/${id}/cancel`,{}, {headers:{'X-Client-Type':chatClientType(navigator)}})
export const getAnnualLeave=(year,admin=false,config={})=>api.get(admin?'/attendance/annual-leave/company':'/attendance/annual-leave',{...config,params:{year}})
export const saveLeaveSettlement=data=>api.post('/attendance/annual-leave/settlement',data,{headers:{'X-Client-Type':chatClientType(navigator)}})

export const getClockCorrections=(company=false,config={})=>api.get('/attendance/clock-corrections',{...config,params:{company}})
export const requestClockCorrection=data=>api.post('/attendance/clock-corrections',data,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const confirmClockCorrection=(id,payload={})=>api.post(`/attendance/clock-corrections/${id}/confirm`,payload,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const decideClockCorrection=(id,payload)=>api.post(`/attendance/clock-corrections/${id}/decision`,payload,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const cancelClockCorrection=id=>api.post(`/attendance/clock-corrections/${id}/cancel`,{},{headers:{'X-Client-Type':chatClientType(navigator)}})

export const updateClockCorrection=(id,data)=>api.put(`/attendance/clock-corrections/${id}`,data,{headers:{'X-Client-Type':chatClientType(navigator)}})
export const getAttendanceApplicationRecords=(kind,company=false,config={})=>api.get(`/attendance/application-records/${kind}`,{...config,params:{company}})
export const amendAttendanceApplication=(kind,id,data)=>api.put(`/attendance/application-records/${kind}/${id}`,data,{headers:{'X-Client-Type':chatClientType(navigator)},timeout:90000})
