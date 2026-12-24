import {defineConfig} from '@playwright/test'

export default defineConfig({
  testDir:'e2e',
  use:{baseURL:'http://127.0.0.1:18764', channel:'chrome', screenshot:'only-on-failure'},
  webServer:{
    command:'cd .. && .venv313/bin/python -m tests.e2e_server',
    url:'http://127.0.0.1:18764/api/health',
  },
  projects:[
    {name:'desktop',use:{viewport:{width:1440,height:940}}},
    {name:'mobile',use:{viewport:{width:375,height:812},hasTouch:true}},
  ],
})
