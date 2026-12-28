import { spawn,spawnSync } from 'node:child_process'
import { openSync, mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs'
const dir='dist/geo-journey-uat'
mkdirSync(dir,{recursive:true})
const state=dir+'/status.json'
if(process.argv[2]==='worker'){
 writeFileSync(state,JSON.stringify({stage:'build',pid:process.pid}))
 const log=openSync(dir+'/build.log','a')
 const result=spawnSync('node_modules/.bin/vite',['build','--config','previews/geo-journey/vite.config.ts'],{env:{...process.env,NODE_OPTIONS:'--max-old-space-size=9900'},stdio:['ignore',log,log]})
 if(result.status!==0){writeFileSync(state,JSON.stringify({stage:'build-failed',status:result.status,signal:result.signal}));process.exit(1)}
 writeFileSync(state,JSON.stringify({stage:'verify',pid:process.pid}))
 const test=openSync(dir+'/verify.log','a')
 const verify=spawnSync(process.execPath,['previews/geo-journey/verify.mjs'],{stdio:['ignore',test,test]})
 writeFileSync(state,JSON.stringify({stage:verify.status===0?'passed':'verify-failed',status:verify.status,signal:verify.signal}))
}else if(process.argv[2]==='status'){
 const status=existsSync(state)?JSON.parse(readFileSync(state,'utf8')):{stage:'not started'}
 console.log(JSON.stringify(status))
 if(status.pid){try{process.kill(status.pid,0);console.log('Worker alive')}catch{console.log('Worker not alive')}}
 for(const name of ['build.log','verify.log']){const path=dir+'/'+name;if(existsSync(path)){const lines=readFileSync(path,'utf8').trim().split('\n');console.log(name+' (last 8 lines):\n'+lines.slice(-8).join('\n').slice(-3500))}}
}else{
 const log=openSync(dir+'/worker.log','a')
 const child=spawn(process.execPath,['previews/geo-journey/run.mjs','worker'],{detached:true,stdio:['ignore',log,log]})
 child.unref()
 console.log('Started preview build and verification PID '+child.pid)
}
