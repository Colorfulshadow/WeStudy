// 自动生成，不要手改。重新生成：pnpm gen:api

export interface paths {
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/setup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Setup
         * @description 系统里还没有任何账号时，创建管理员并登录。
         */
        post: operations["setup_api_setup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["login_api_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logout_api_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Me */
        get: operations["get_me_api_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Patch Me */
        patch: operations["patch_me_api_me_patch"];
        trace?: never;
    };
    "/api/invites/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Inspect Invite */
        get: operations["inspect_invite_api_invites__token__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/invites/{token}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept Invite */
        post: operations["accept_invite_api_invites__token__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/admin/invites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Invites */
        get: operations["list_invites_api_admin_invites_get"];
        put?: never;
        /** Create Invite */
        post: operations["create_invite_api_admin_invites_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/admin/invites/{invite_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Invite */
        delete: operations["revoke_invite_api_admin_invites__invite_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/admin/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Users */
        get: operations["list_users_api_admin_users_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/admin/users/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Patch User */
        patch: operations["patch_user_api_admin_users__user_id__patch"];
        trace?: never;
    };
    "/api/courses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Courses */
        get: operations["list_courses_api_courses_get"];
        put?: never;
        /** Post Course */
        post: operations["post_course_api_courses_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Course */
        get: operations["get_course_api_courses__course_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Course
         * @description 删除课程：课时、视频、字幕、单元和所有人的作答一起删除。
         */
        delete: operations["delete_course_api_courses__course_id__delete"];
        options?: never;
        head?: never;
        /** Patch Course */
        patch: operations["patch_course_api_courses__course_id__patch"];
        trace?: never;
    };
    "/api/courses/{course_id}/lesson-order": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Put Lesson Order */
        put: operations["put_lesson_order_api_courses__course_id__lesson_order_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Members */
        get: operations["list_members_api_courses__course_id__members_get"];
        put?: never;
        /**
         * Invite Member
         * @description 邀请一个已注册的人加入这门课（对方接受后才成为成员）。
         */
        post: operations["invite_member_api_courses__course_id__members_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/members/candidates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search Candidates
         * @description 搜已注册的人（按名字或邮箱），不包括已经是成员的。
         */
        get: operations["search_candidates_api_courses__course_id__members_candidates_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/members/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove Member
         * @description 所有者把人移出课程（或撤回还没接受的邀请）；成员也可以自己退出。
         */
        delete: operations["remove_member_api_courses__course_id__members__user_id__delete"];
        options?: never;
        head?: never;
        /** Change Role */
        patch: operations["change_role_api_courses__course_id__members__user_id__patch"];
        trace?: never;
    };
    "/api/course-invites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** My Invites */
        get: operations["my_invites_api_course_invites_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/course-invites/{invite_id}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept Invite */
        post: operations["accept_invite_api_course_invites__invite_id__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/course-invites/{invite_id}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decline Invite */
        post: operations["decline_invite_api_course_invites__invite_id__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/lessons": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Lessons
         * @description 批量创建课时，返回各自的上传。
         */
        post: operations["create_lessons_api_courses__course_id__lessons_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/continue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Continue Lesson
         * @description 整理中断后继续。
         */
        post: operations["continue_lesson_api_lessons__lesson_id__continue_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/continue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Continue Course
         * @description 全部继续：这门课里所有中断的课时。
         */
        post: operations["continue_course_api_courses__course_id__continue_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/reprepare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reprepare Lesson
         * @description 从头重新整理：用当前模型重新生成全部单元。新内容出来之前，旧单元照常能学。
         */
        post: operations["reprepare_lesson_api_lessons__lesson_id__reprepare_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Lesson */
        get: operations["get_lesson_api_lessons__lesson_id__get"];
        put?: never;
        post?: never;
        /** Delete Lesson Api */
        delete: operations["delete_lesson_api_api_lessons__lesson_id__delete"];
        options?: never;
        head?: never;
        /** Patch Lesson */
        patch: operations["patch_lesson_api_lessons__lesson_id__patch"];
        trace?: never;
    };
    "/api/lessons/{lesson_id}/video": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Video
         * @description 视频文件，支持拖动进度（Range）。
         */
        get: operations["get_video_api_lessons__lesson_id__video_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/captions.vtt": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Captions */
        get: operations["get_captions_api_lessons__lesson_id__captions_vtt_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/transcript": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Transcript */
        get: operations["get_transcript_api_lessons__lesson_id__transcript_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/frame": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Frame
         * @description 视频在某一时刻的截图（按秒缓存）。
         */
        get: operations["get_frame_api_lessons__lesson_id__frame_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/lessons/{lesson_id}/progress": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Put Progress */
        put: operations["put_progress_api_lessons__lesson_id__progress_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/units/{unit_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Unit */
        get: operations["get_unit_api_units__unit_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/me/continue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Continue
         * @description 最近学过的 3 门课，各给出“下一步”：没学完的课时，或学完后的下一课时。
         */
        get: operations["get_continue_api_me_continue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Find Unfinished
         * @description 按文件名、大小、修改时间找回未完成的上传。
         */
        post: operations["find_unfinished_api_uploads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/uploads/{upload_id}/chunks/{index}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Put Chunk */
        put: operations["put_chunk_api_uploads__upload_id__chunks__index__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/uploads/{upload_id}/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Complete Upload
         * @description 所有分片到齐：文件归位，开始处理。
         */
        post: operations["complete_upload_api_uploads__upload_id__complete_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/uploads/{upload_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Cancel Upload
         * @description 放弃一次没传完的上传：连同为它建的课时或资料一起删掉。
         */
        delete: operations["cancel_upload_api_uploads__upload_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Practice */
        get: operations["get_practice_api_practice__item_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Put Draft */
        put: operations["put_draft_api_practice__item_id__draft_put"];
        post?: never;
        /**
         * Delete Draft
         * @description 不要这份草稿了（点了“再做一次”从空白开始）：写的和“接着改”的那次都清掉，要过的提示还算。
         */
        delete: operations["delete_draft_api_practice__item_id__draft_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/hints": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reveal Hint
         * @description 再给一条提示（整理时已经生成好，不调用模型）。用过几条会记在下一次作答里。
         */
        post: operations["reveal_hint_api_practice__item_id__hints_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/attempts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Post Attempt
         * @description 交一次作答。手写的除了导出的图片，还带上笔迹（“接着改”时放回纸上）。
         *
         *     草稿是“接着改”出来的：这次作答记下是在哪次上改的，批改时对照着那一次评价。
         */
        post: operations["post_attempt_api_practice__item_id__attempts_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/attempts/{attempt_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Attempt */
        get: operations["get_attempt_api_attempts__attempt_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/attempts/{attempt_id}/regrade": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Regrade Attempt
         * @description 批改失败后重试同一次作答。
         */
        post: operations["regrade_attempt_api_attempts__attempt_id__regrade_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/attempts/{attempt_id}/revise": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revise Attempt
         * @description 接着改：把这次作答放回草稿（文字、手写笔迹），在它上面改；提交后批改会对照着这一次评价。
         *
         *     拍照的照片不进草稿，浏览器自己把这次的几张取回来。
         */
        post: operations["revise_attempt_api_attempts__attempt_id__revise_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/attempts/{attempt_id}/images/{index}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Attempt Image */
        get: operations["get_attempt_image_api_attempts__attempt_id__images__index__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/variants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Post Variant
         * @description 换一道同类题：让模型出一道同一方法的新题（只有自己能看到）。
         *
         *     出好之前新题的 status 是 generating，前端轮询 GET /practice/{id} 等它变成 ready。
         */
        post: operations["post_variant_api_practice__item_id__variants_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/units/{unit_id}/practice": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Post Unit Practice
         * @description 这个单元还没有练习题时出一道（照着单元的知识点、例题和方法）。
         *
         *     整理单元时本来会顺带出题；从旧系统搬来的单元没有（旧系统的题是做的时候才出的）。
         *     已经有题就返回那一道；上次没出成就再出一次。出好之前 status 是 generating。
         */
        post: operations["post_unit_practice_api_units__unit_id__practice_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/solution": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Solution
         * @description 参考解答：提交过才给。
         */
        get: operations["get_solution_api_practice__item_id__solution_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/mistakes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Mistakes
         * @description 错题本：按方法分组。默认不显示已掌握的。
         */
        get: operations["list_mistakes_api_mistakes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/mistakes/due": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Due
         * @description 今天到期的题（到期重做一次一题地做）。只算开了“到期重做”的课程。
         */
        get: operations["list_due_api_mistakes_due_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/practice/{item_id}/mistake": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Put Mistake
         * @description 把这道题加进错题本（批改完由用户决定）。
         */
        put: operations["put_mistake_api_practice__item_id__mistake_put"];
        post?: never;
        /**
         * Delete Mistake
         * @description 移出错题本；本来就不在里面也算成功。
         */
        delete: operations["delete_mistake_api_practice__item_id__mistake_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/units/{unit_id}/questions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Questions
         * @description 我在这个单元问过的问题，从早到晚。
         */
        get: operations["list_questions_api_units__unit_id__questions_get"];
        put?: never;
        /**
         * Ask
         * @description 提一个问题：后台去问模型，网页轮询 /questions/{id} 拿回答。
         */
        post: operations["ask_api_units__unit_id__questions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/questions/{question_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Question */
        get: operations["get_question_api_questions__question_id__get"];
        put?: never;
        post?: never;
        /** Delete Question */
        delete: operations["delete_question_api_questions__question_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/questions/{question_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Retry Question
         * @description 没答上来的再问一次。
         */
        post: operations["retry_question_api_questions__question_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Course Documents
         * @description 这门课的资料。
         */
        get: operations["list_course_documents_api_courses__course_id__documents_get"];
        put?: never;
        /**
         * Add Document
         * @description 给课程添加资料：上传一份新的 PDF，或者从已上传的资料里选一份（不重复上传）。
         */
        post: operations["add_document_api_courses__course_id__documents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/documents/{document_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove Document
         * @description 从本课程移除。别的课程还在用时不删文件。
         */
        delete: operations["remove_document_api_courses__course_id__documents__document_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My Documents
         * @description 我上传过的资料（“从已上传的资料中选”用）。
         */
        get: operations["my_documents_api_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/file": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get File
         * @description 整本 PDF，交给浏览器自带的阅读器（自带页内搜索）。
         */
        get: operations["get_file_api_documents__document_id__file_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/pages/{page_no}.png": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Page Image
         * @description 某一页的图（第一次看时渲染，之后用缓存；缓存可以随时删）。
         */
        get: operations["get_page_image_api_documents__document_id__pages__page_no__png_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/courses/{course_id}/documents/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search Documents
         * @description 在本课程的全部资料里搜：返回命中的页和命中位置前后的一小段。
         */
        get: operations["search_documents_api_courses__course_id__documents_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Retry Document
         * @description 解析失败后重试；装好 PDF 识别模型后，让还没识别的扫描页开始识别。
         */
        post: operations["retry_document_api_documents__document_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Search */
        get: operations["search_api_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/subjects": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Subjects */
        get: operations["list_subjects_api_subjects_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/model": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Model */
        get: operations["get_model_api_settings_model_get"];
        /**
         * Put Model
         * @description 自动重试和高级参数：改了就存，不需要重新测试。地址、模型、密钥、协议走“测试并保存”。
         */
        put: operations["put_model_api_settings_model_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/model/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Model
         * @description 测试并保存：通过了才保存；没通过时原来的配置不动。
         */
        post: operations["test_model_api_settings_model_test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/model/backups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Backup
         * @description 加一个备用模型或改一个已有的：和主模型一样，测试通过了才保存。
         */
        post: operations["test_backup_api_settings_model_backups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/model/backups/{backup_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Backup */
        delete: operations["delete_backup_api_settings_model_backups__backup_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/model/backups/order": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Order Backups
         * @description 调整备用模型的先后：ids 按新的顺序列出全部备用模型。
         */
        put: operations["order_backups_api_settings_model_backups_order_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings/network": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Network */
        get: operations["get_network_api_settings_network_get"];
        /**
         * Put Network
         * @description 允许 / 不允许局域网访问。保存后服务自己重启一下，换一个监听地址。
         */
        put: operations["put_network_api_settings_network_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Usage
         * @description 按天、按用途、按课程汇总的模型用量。天按这台电脑的本地时间分。
         */
        get: operations["get_usage_api_usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/local-models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Local Models */
        get: operations["list_local_models_api_local_models_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/local-models/{name}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Download Local Model
         * @description 开始或继续下载（从断点接着下）。
         */
        post: operations["download_local_model_api_local_models__name__download_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/local-models/{name}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pause Local Model */
        post: operations["pause_local_model_api_local_models__name__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/local-models/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Local Model */
        delete: operations["delete_local_model_api_local_models__name__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/local-models/device": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Put Device
         * @description 运行设备：自动（有显卡用显卡），或者手动改成只用 CPU。
         */
        put: operations["put_device_api_local_models_device_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AcceptIn */
        AcceptIn: {
            /** Name */
            name: string;
            /** Email */
            email: string;
            /** Password */
            password: string;
        };
        /** AttemptOut */
        AttemptOut: {
            /** Id */
            id: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "hand" | "type" | "photo";
            /** Text */
            text: string;
            /** Image Count */
            image_count: number;
            /** Hints Used */
            hints_used: number;
            /**
             * Status
             * @enum {string}
             */
            status: "grading" | "graded" | "failed";
            /**
             * Verdict
             * @enum {string}
             */
            verdict: "" | "correct" | "partial" | "wrong";
            /** Comment */
            comment: string;
            /** Next Step */
            next_step: string;
            /** Change */
            change: string;
            /** Previous Id */
            previous_id: number | null;
            /** Can Revise */
            can_revise: boolean;
            /** Error */
            error: string;
            /**
             * Blocked
             * @enum {string}
             */
            blocked: "" | "no_model";
        };
        /**
         * BackupModel
         * @description 一个备用模型：主模型出错时按顺序换用。
         */
        BackupModel: {
            /** Id */
            id: number;
            /** Base Url */
            base_url: string;
            /** Model */
            model: string;
            /** Key Tail */
            key_tail: string;
            /**
             * Protocol Pref
             * @enum {string}
             */
            protocol_pref: "auto" | "openai" | "anthropic";
            /**
             * Protocol
             * @enum {string}
             */
            protocol: "" | "openai" | "anthropic";
            /** Supports Images */
            supports_images: boolean;
            /** Tested Ok */
            tested_ok: boolean;
        };
        /** BackupOrderIn */
        BackupOrderIn: {
            /** Ids */
            ids: number[];
        };
        /** BackupTestIn */
        BackupTestIn: {
            /** Base Url */
            base_url: string;
            /** Model */
            model: string;
            /** Api Key */
            api_key: string | null;
            /**
             * Protocol Pref
             * @enum {string}
             */
            protocol_pref: "auto" | "openai" | "anthropic";
            /** Id */
            id?: number | null;
        };
        /** Body_post_attempt_api_practice__item_id__attempts_post */
        Body_post_attempt_api_practice__item_id__attempts_post: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "hand" | "type" | "photo";
            /**
             * Text
             * @default
             */
            text: string;
            /**
             * Strokes
             * @default
             */
            strokes: string;
            /** Images */
            images?: string[] | null;
        };
        /** Candidate */
        Candidate: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Email */
            email: string;
        };
        /** ContinueCard */
        ContinueCard: {
            /** Course Id */
            course_id: number;
            /** Course Name */
            course_name: string;
            /** Lesson Id */
            lesson_id: number;
            /** Lesson Title */
            lesson_title: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "resume" | "next";
            /** Unit Idx */
            unit_idx: number;
            /** Unit Count */
            unit_count: number;
            /** Minutes Left */
            minutes_left: number;
            /** Duration Ms */
            duration_ms: number;
            /** Frame Ms */
            frame_ms: number;
            /** Video Ready */
            video_ready: boolean;
            /** Segments */
            segments: components["schemas"]["ContinueSegment"][];
        };
        /** ContinueSegment */
        ContinueSegment: {
            /** Start Ms */
            start_ms: number;
            /** End Ms */
            end_ms: number;
            /**
             * State
             * @enum {string}
             */
            state: "done" | "current" | "todo";
        };
        /** CourseCard */
        CourseCard: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Subject */
            subject: string;
            /** Category */
            category: string;
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "editor" | "viewer";
            /** Lesson Count */
            lesson_count: number;
            /** Finished Count */
            finished_count: number;
            /** Started */
            started: boolean;
            /** Busy Count */
            busy_count: number;
        };
        /** CourseDetail */
        CourseDetail: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Subject */
            subject: string;
            /** Category */
            category: string;
            /** Review Enabled */
            review_enabled: boolean;
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "editor" | "viewer";
            /** Lessons */
            lessons: components["schemas"]["LessonRow"][];
            /** Mistake Count */
            mistake_count: number;
        };
        /** CourseHit */
        CourseHit: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Subject */
            subject: string;
        };
        /** CourseIn */
        CourseIn: {
            /** Name */
            name: string;
            /**
             * Subject
             * @default
             */
            subject: string;
            /**
             * Category
             * @default
             */
            category: string;
        };
        /** CourseInviteOut */
        CourseInviteOut: {
            /** Id */
            id: number;
            /** Course Id */
            course_id: number;
            /** Course Name */
            course_name: string;
            /** Inviter Name */
            inviter_name: string;
            /**
             * Role
             * @enum {string}
             */
            role: "editor" | "viewer";
        };
        /** CourseOption */
        CourseOption: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Subject */
            subject: string;
        };
        /** CoursePatch */
        CoursePatch: {
            /** Name */
            name?: string | null;
            /** Subject */
            subject?: string | null;
            /** Category */
            category?: string | null;
            /** Review Enabled */
            review_enabled?: boolean | null;
        };
        /** CourseRef */
        CourseRef: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Subject */
            subject: string;
        };
        /** DeviceIn */
        DeviceIn: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "auto" | "cpu";
        };
        /** DocumentHit */
        DocumentHit: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Course Id */
            course_id: number;
            /** Course Name */
            course_name: string;
        };
        /** DocumentRow */
        DocumentRow: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Size */
            size: number;
            /** Page Count */
            page_count: number;
            /**
             * Status
             * @enum {string}
             */
            status: "uploading" | "extracting" | "ocr" | "ready" | "failed";
            /** Scanned Pages */
            scanned_pages: number;
            /** Ocr Done */
            ocr_done: number;
            /** Ocr Available */
            ocr_available: boolean;
            /** Error */
            error: string;
            /** Upload Percent */
            upload_percent: number | null;
            /** Mine */
            mine: boolean;
        };
        /** DraftIn */
        DraftIn: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "hand" | "type" | "photo";
            /**
             * Text
             * @default
             */
            text: string;
            /**
             * Strokes
             * @default
             */
            strokes: string;
        };
        /** DraftOut */
        DraftOut: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "hand" | "type" | "photo";
            /** Text */
            text: string;
            /** Strokes */
            strokes: string;
            /** Base Attempt Id */
            base_attempt_id: number | null;
        };
        /** Example */
        Example: {
            /** Title */
            title: string;
            /**
             * Body
             * @default
             */
            body: string;
            /**
             * Steps
             * @default []
             */
            steps: components["schemas"]["ExampleStep"][];
            /** Source Ms */
            source_ms?: number | null;
            /**
             * Tag
             * @default
             * @enum {string}
             */
            tag: "" | "ai" | "standard" | "outline";
        };
        /** ExampleStep */
        ExampleStep: {
            /** Label */
            label: string;
            /** Body */
            body: string;
        };
        /** ExplainBlock */
        ExplainBlock: {
            /** Title */
            title: string;
            /** Body */
            body: string;
            /**
             * Detail
             * @default
             */
            detail: string;
            /** Source Ms */
            source_ms?: number | null;
            /**
             * Tag
             * @default
             * @enum {string}
             */
            tag: "" | "ai" | "standard" | "outline";
        };
        /** FileIn */
        FileIn: {
            /** Filename */
            filename: string;
            /** Size */
            size: number;
            /** Mtime Ms */
            mtime_ms: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Health */
        Health: {
            /** Status */
            status: string;
            /** Version */
            version: string;
            /** Needs Setup */
            needs_setup: boolean;
            /** Instance */
            instance: string;
        };
        /** HintsOut */
        HintsOut: {
            /** Hints */
            hints: string[];
        };
        /** InviteCreated */
        InviteCreated: {
            /** Id */
            id: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Status
             * @enum {string}
             */
            status: "pending" | "used" | "expired" | "revoked";
            /** Used By Name */
            used_by_name: string | null;
            /** Token */
            token: string;
        };
        /** InviteInfo */
        InviteInfo: {
            /** Inviter Name */
            inviter_name: string;
        };
        /** InviteMemberIn */
        InviteMemberIn: {
            /** User Id */
            user_id: number;
            /**
             * Role
             * @enum {string}
             */
            role: "editor" | "viewer";
        };
        /** InviteRow */
        InviteRow: {
            /** Id */
            id: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Status
             * @enum {string}
             */
            status: "pending" | "used" | "expired" | "revoked";
            /** Used By Name */
            used_by_name: string | null;
        };
        /** LessonBatchIn */
        LessonBatchIn: {
            /** Batch Id */
            batch_id: string;
            /** Items */
            items: components["schemas"]["NewLessonIn"][];
        };
        /** LessonDetail */
        LessonDetail: {
            /** Id */
            id: number;
            course: components["schemas"]["CourseRef"];
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "editor" | "viewer";
            row: components["schemas"]["LessonRow"];
            /** Title */
            title: string;
            /** Summary */
            summary: string;
            /** Has Transcript */
            has_transcript: boolean;
            /** Sentence Count */
            sentence_count: number;
            /** Units */
            units: components["schemas"]["UnitBrief"][];
            progress: components["schemas"]["LessonProgress"];
            /** Estimated Minutes */
            estimated_minutes: number;
            /** Update Available */
            update_available: boolean;
            next_lesson: components["schemas"]["LessonRef"] | null;
            /** Model Ready */
            model_ready: boolean;
        };
        /** LessonHit */
        LessonHit: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Course Name */
            course_name: string;
        };
        /** LessonOrderIn */
        LessonOrderIn: {
            /** Lesson Ids */
            lesson_ids: number[];
        };
        /** LessonPatch */
        LessonPatch: {
            /** Title */
            title: string;
        };
        /** LessonProgress */
        LessonProgress: {
            /** Unit Idx */
            unit_idx: number;
            /** Tab */
            tab: number;
            /**
             * View
             * @enum {string}
             */
            view: "study" | "video" | "split";
            /** Video Ms */
            video_ms: number;
            /** Study Seconds */
            study_seconds: number;
            /** Finished */
            finished: boolean;
            /** Learned */
            learned: number[];
            /** Watched Percent */
            watched_percent: number;
        };
        /** LessonRef */
        LessonRef: {
            /** Id */
            id: number;
            /** Title */
            title: string;
        };
        /** LessonRow */
        LessonRow: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Duration Ms */
            duration_ms: number;
            /**
             * Status
             * @enum {string}
             */
            status: "uploading" | "processing" | "ready" | "interrupted" | "unplayable";
            /**
             * Stage
             * @enum {string}
             */
            stage: "" | "queued" | "video" | "stt" | "prepare";
            /** Progress Done */
            progress_done: number;
            /** Progress Total */
            progress_total: number;
            /**
             * Interrupt Reason
             * @enum {string}
             */
            interrupt_reason: "" | "quota" | "unreachable" | "no_model" | "no_stt_model" | "failed";
            /** Retry At */
            retry_at: string | null;
            /** Error */
            error: string;
            /** Upload Percent */
            upload_percent: number | null;
            /** Upload Active */
            upload_active: boolean;
            /** Video Ready */
            video_ready: boolean;
            /** Unit Count */
            unit_count: number;
            /** Learned Count */
            learned_count: number;
            /** Finished */
            finished: boolean;
            /** Watched Percent */
            watched_percent: number;
        };
        /** LocalModelOut */
        LocalModelOut: {
            /** Name */
            name: string;
            /** Title */
            title: string;
            /** Note */
            note: string;
            /** Size Bytes */
            size_bytes: number;
            /**
             * Status
             * @enum {string}
             */
            status: "absent" | "downloading" | "paused" | "ready" | "failed";
            /** Downloaded Bytes */
            downloaded_bytes: number;
            /** Step */
            step: string;
            /** Device */
            device: string;
            /** Error */
            error: string;
        };
        /** LocalModelsOut */
        LocalModelsOut: {
            /** Models */
            models: components["schemas"]["LocalModelOut"][];
            /**
             * Device Mode
             * @enum {string}
             */
            device_mode: "auto" | "cpu";
            /** Device Detected */
            device_detected: string;
            /** Models Dir */
            models_dir: string;
            /** Free Bytes */
            free_bytes: number;
        };
        /** LoginIn */
        LoginIn: {
            /** Email */
            email: string;
            /** Password */
            password: string;
        };
        /** Me */
        Me: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Email */
            email: string;
            /**
             * Role
             * @enum {string}
             */
            role: "admin" | "member";
        };
        /** MePatch */
        MePatch: {
            /** Name */
            name?: string | null;
            /** Current Password */
            current_password?: string | null;
            /** New Password */
            new_password?: string | null;
        };
        /** MemberPatch */
        MemberPatch: {
            /**
             * Role
             * @enum {string}
             */
            role: "editor" | "viewer";
        };
        /** MemberRow */
        MemberRow: {
            /** User Id */
            user_id: number;
            /** Name */
            name: string;
            /** Email */
            email: string;
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "editor" | "viewer";
            /** Me */
            me: boolean;
        };
        /** MembersOut */
        MembersOut: {
            /** Members */
            members: components["schemas"]["MemberRow"][];
            /** Pending */
            pending: components["schemas"]["PendingRow"][];
        };
        /** MethodGroupOut */
        MethodGroupOut: {
            /** Method */
            method: string;
            /** Open Count */
            open_count: number;
            /** Mistakes */
            mistakes: components["schemas"]["MistakeOut"][];
        };
        /** MistakeMark */
        MistakeMark: {
            /** In Mistakes */
            in_mistakes: boolean;
        };
        /** MistakeOut */
        MistakeOut: {
            /** Id */
            id: number;
            /** Item Id */
            item_id: number;
            /** Unit Id */
            unit_id: number;
            /** Lesson Id */
            lesson_id: number;
            /** Lesson Title */
            lesson_title: string;
            /** Course Id */
            course_id: number;
            /** Course Name */
            course_name: string;
            /** Unit Idx */
            unit_idx: number | null;
            /** Method */
            method: string;
            /** Prompt */
            prompt: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "unit" | "variant";
            /**
             * Last Verdict
             * @enum {string}
             */
            last_verdict: "wrong" | "partial" | "correct";
            /** Mastered */
            mastered: boolean;
            /** Due */
            due: boolean;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MistakesOut */
        MistakesOut: {
            /** Groups */
            groups: components["schemas"]["MethodGroupOut"][];
            /** Due Count */
            due_count: number;
            /** Due Courses */
            due_courses: string[];
            /** Courses */
            courses: components["schemas"]["CourseOption"][];
        };
        /** ModelPatch */
        ModelPatch: {
            /** Auto Retry */
            auto_retry?: boolean | null;
            /** Effort Prepare */
            effort_prepare?: ("low" | "medium" | "high") | null;
            /** Effort Grade */
            effort_grade?: ("low" | "medium" | "high") | null;
            /** Max Output Tokens */
            max_output_tokens?: number | null;
            /** Context Tokens */
            context_tokens?: number | null;
            /** Daily Call Limit */
            daily_call_limit?: number | null;
            /** Prepare Parallel */
            prepare_parallel?: number | null;
            /** Price Input */
            price_input?: number | null;
            /** Price Output */
            price_output?: number | null;
            /** Price Cache Write */
            price_cache_write?: number | null;
            /** Price Cache Read */
            price_cache_read?: number | null;
            /** Price Currency */
            price_currency?: ("CNY" | "USD") | null;
        };
        /** ModelSettings */
        ModelSettings: {
            /** Base Url */
            base_url: string;
            /** Model */
            model: string;
            /** Key Tail */
            key_tail: string;
            /**
             * Protocol Pref
             * @enum {string}
             */
            protocol_pref: "auto" | "openai" | "anthropic";
            /**
             * Protocol
             * @enum {string}
             */
            protocol: "" | "openai" | "anthropic";
            /** Supports Images */
            supports_images: boolean;
            /** Supports Cache */
            supports_cache: boolean;
            /** Tested Ok */
            tested_ok: boolean;
            /** Tested At */
            tested_at: string | null;
            /** Auto Retry */
            auto_retry: boolean;
            /**
             * Effort Prepare
             * @enum {string}
             */
            effort_prepare: "low" | "medium" | "high";
            /**
             * Effort Grade
             * @enum {string}
             */
            effort_grade: "low" | "medium" | "high";
            /** Max Output Tokens */
            max_output_tokens: number;
            /** Context Tokens */
            context_tokens: number;
            /** Daily Call Limit */
            daily_call_limit: number;
            /** Prepare Parallel */
            prepare_parallel: number;
            /** Price Input */
            price_input: number;
            /** Price Output */
            price_output: number;
            /** Price Cache Write */
            price_cache_write: number;
            /** Price Cache Read */
            price_cache_read: number;
            /**
             * Price Currency
             * @enum {string}
             */
            price_currency: "CNY" | "USD";
            /** Backups */
            backups: components["schemas"]["BackupModel"][];
        };
        /** ModelTestIn */
        ModelTestIn: {
            /** Base Url */
            base_url: string;
            /** Model */
            model: string;
            /** Api Key */
            api_key: string | null;
            /**
             * Protocol Pref
             * @enum {string}
             */
            protocol_pref: "auto" | "openai" | "anthropic";
        };
        /** ModelTestOut */
        ModelTestOut: {
            /** Ok */
            ok: boolean;
            /** Error */
            error: string;
            settings: components["schemas"]["ModelSettings"];
        };
        /** NetworkIn */
        NetworkIn: {
            /** Lan */
            lan: boolean;
        };
        /** NetworkOut */
        NetworkOut: {
            /** Lan */
            lan: boolean;
            /** Fixed */
            fixed: boolean;
            /** Port */
            port: number;
            /** Addresses */
            addresses: string[];
            /** Restarting */
            restarting: boolean;
        };
        /**
         * NewDocumentIn
         * @description 二选一：file 上传一份新的；document_id 从已上传的资料里选一份。
         */
        NewDocumentIn: {
            file?: components["schemas"]["FileIn"] | null;
            /** Document Id */
            document_id?: number | null;
        };
        /** NewDocumentOut */
        NewDocumentOut: {
            document: components["schemas"]["DocumentRow"];
            upload: components["schemas"]["UploadState"] | null;
        };
        /** NewLessonIn */
        NewLessonIn: {
            /** Title */
            title: string;
            /** Title Edited */
            title_edited: boolean;
            /** Title Weak */
            title_weak: boolean;
            /** Seq */
            seq: number | null;
            file: components["schemas"]["FileIn"];
        };
        /** NewLessonOut */
        NewLessonOut: {
            /** Lesson Id */
            lesson_id: number;
            /** Title */
            title: string;
            upload: components["schemas"]["UploadState"];
        };
        /** PageHit */
        PageHit: {
            /** Document Id */
            document_id: number;
            /** Document Title */
            document_title: string;
            /** Page No */
            page_no: number;
            /** Snippet */
            snippet: string;
        };
        /** PageRef */
        PageRef: {
            /** Document Id */
            document_id: number;
            /** Document Title */
            document_title: string;
            /** Page No */
            page_no: number;
        };
        /**
         * PendingRow
         * @description 已经邀请、对方还没接受的。
         */
        PendingRow: {
            /** Invite Id */
            invite_id: number;
            /** User Id */
            user_id: number;
            /** Name */
            name: string;
            /** Email */
            email: string;
            /**
             * Role
             * @enum {string}
             */
            role: "editor" | "viewer";
        };
        /** Point */
        Point: {
            /** Label */
            label: string;
            /** Body */
            body: string;
            /** Source Ms */
            source_ms?: number | null;
        };
        /** PracticeItemOut */
        PracticeItemOut: {
            /** Id */
            id: number;
            /** Unit Id */
            unit_id: number;
            /** Lesson Id */
            lesson_id: number;
            /** Method */
            method: string;
            /** Prompt */
            prompt: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "unit" | "variant";
            /**
             * Status
             * @enum {string}
             */
            status: "ready" | "generating" | "failed";
            /** Error */
            error: string;
            /** Hint Total */
            hint_total: number;
        };
        /** PracticeState */
        PracticeState: {
            item: components["schemas"]["PracticeItemOut"];
            /** Hints */
            hints: string[];
            draft: components["schemas"]["DraftOut"] | null;
            /** Attempts */
            attempts: components["schemas"]["AttemptOut"][];
            /** Images Supported */
            images_supported: boolean;
            /** In Mistakes */
            in_mistakes: boolean;
        };
        /** ProgressIn */
        ProgressIn: {
            /** Unit Idx */
            unit_idx?: number | null;
            /** Tab */
            tab?: number | null;
            /** View */
            view?: ("study" | "video" | "split") | null;
            /** Video Ms */
            video_ms?: number | null;
            /** Learned Idx */
            learned_idx?: number | null;
            /** Add Seconds */
            add_seconds?: number | null;
            /** Switch Version */
            switch_version?: boolean | null;
            /** Watched */
            watched?: [
                number,
                number
            ][] | null;
            /** Finished */
            finished?: boolean | null;
        };
        /** QuestionIn */
        QuestionIn: {
            /**
             * Quote
             * @default
             */
            quote: string;
            /**
             * Question
             * @default
             */
            question: string;
        };
        /** QuestionOut */
        QuestionOut: {
            /** Id */
            id: number;
            /** Unit Id */
            unit_id: number;
            /** Quote */
            quote: string;
            /** Question */
            question: string;
            /** Answer */
            answer: string;
            /**
             * Status
             * @enum {string}
             */
            status: "asking" | "answered" | "failed";
            /** Error */
            error: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** ResumeIn */
        ResumeIn: {
            /** Files */
            files: components["schemas"]["FileIn"][];
        };
        /** ResumeMatch */
        ResumeMatch: {
            /** Index */
            index: number;
            upload: components["schemas"]["UploadState"];
            /** Course Id */
            course_id: number | null;
            /** Lesson Id */
            lesson_id: number | null;
            /** Document Id */
            document_id: number | null;
            /** Title */
            title: string;
        };
        /** SearchResults */
        SearchResults: {
            /** Courses */
            courses: components["schemas"]["CourseHit"][];
            /** Lessons */
            lessons: components["schemas"]["LessonHit"][];
            /** Units */
            units: components["schemas"]["UnitHit"][];
            /** Documents */
            documents: components["schemas"]["DocumentHit"][];
        };
        /** Sentence */
        Sentence: {
            /** S */
            s: number;
            /** E */
            e: number;
            /** T */
            t: string;
        };
        /** SetupIn */
        SetupIn: {
            /** Name */
            name: string;
            /** Email */
            email: string;
            /** Password */
            password: string;
        };
        /** SolutionOut */
        SolutionOut: {
            /** Solution */
            solution: string;
        };
        /** SubjectOut */
        SubjectOut: {
            /** Name */
            name: string;
            /** Keywords */
            keywords: string[];
            /** Review Default On */
            review_default_on: boolean;
        };
        /** Term */
        Term: {
            /** Term */
            term: string;
            /** Body */
            body: string;
        };
        /** TranscriptOut */
        TranscriptOut: {
            /** Sentences */
            sentences: components["schemas"]["Sentence"][];
        };
        /** UnitBody */
        UnitBody: {
            /**
             * Terms
             * @default []
             */
            terms: components["schemas"]["Term"][];
            /**
             * Explain
             * @default []
             */
            explain: components["schemas"]["ExplainBlock"][];
            /**
             * Remember
             * @default []
             */
            remember: string[];
            /**
             * Points
             * @default []
             */
            points: components["schemas"]["Point"][];
            /**
             * Skip
             * @default
             */
            skip: string;
            /**
             * Examples
             * @default []
             */
            examples: components["schemas"]["Example"][];
        };
        /** UnitBrief */
        UnitBrief: {
            /** Id */
            id: number;
            /** Idx */
            idx: number;
            /** Title */
            title: string;
            /** Start Ms */
            start_ms: number;
            /** End Ms */
            end_ms: number;
            /**
             * Importance
             * @enum {string}
             */
            importance: "key" | "skim" | "";
            /** Minutes */
            minutes: number;
            /** Ready */
            ready: boolean;
            /** Learned */
            learned: boolean;
            /** Verdict */
            verdict: ("correct" | "partial" | "wrong") | null;
            /** Grading */
            grading: boolean;
        };
        /** UnitDetail */
        UnitDetail: {
            /** Id */
            id: number;
            /** Lesson Id */
            lesson_id: number;
            /** Idx */
            idx: number;
            /** Title */
            title: string;
            /** Goal */
            goal: string;
            /** Method */
            method: string;
            /** Start Ms */
            start_ms: number;
            /** End Ms */
            end_ms: number;
            body: components["schemas"]["UnitBody"];
            /** Pages */
            pages: components["schemas"]["PageRef"][];
            /** Practice Id */
            practice_id: number | null;
        };
        /** UnitHit */
        UnitHit: {
            /** Id */
            id: number;
            /** Idx */
            idx: number;
            /** Title */
            title: string;
            /** Method */
            method: string;
            /** Lesson Id */
            lesson_id: number;
            /** Lesson Title */
            lesson_title: string;
            /** Course Name */
            course_name: string;
        };
        /** UploadState */
        UploadState: {
            /** Id */
            id: number;
            /** Filename */
            filename: string;
            /** Size */
            size: number;
            /** Chunk Size */
            chunk_size: number;
            /** Total Chunks */
            total_chunks: number;
            /** Received */
            received: number[];
            /** Hashes */
            hashes: string[];
        };
        /** UsageDay */
        UsageDay: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Input Tokens */
            input_tokens: number;
            /** Cache Read Tokens */
            cache_read_tokens: number;
            /** Output Tokens */
            output_tokens: number;
        };
        /** UsageOut */
        UsageOut: {
            /** Days */
            days: components["schemas"]["UsageDay"][];
            /** Calls */
            calls: number;
            /** Input Tokens */
            input_tokens: number;
            /** Output Tokens */
            output_tokens: number;
            /** Cache Hit Rate */
            cache_hit_rate: number | null;
            /** Cost */
            cost: number | null;
            /**
             * Currency
             * @enum {string}
             */
            currency: "CNY" | "USD";
            /** By Purpose */
            by_purpose: components["schemas"]["UsageShare"][];
            /** By Course */
            by_course: components["schemas"]["UsageShare"][];
        };
        /** UsageShare */
        UsageShare: {
            /** Label */
            label: string;
            /** Share */
            share: number;
        };
        /** UserPatch */
        UserPatch: {
            /** Role */
            role?: ("admin" | "member") | null;
            /** Disabled */
            disabled?: boolean | null;
        };
        /** UserRow */
        UserRow: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Email */
            email: string;
            /**
             * Role
             * @enum {string}
             */
            role: "admin" | "member";
            /** Disabled */
            disabled: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
        };
    };
    setup_api_setup_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SetupIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    login_api_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_api_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_me_api_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
        };
    };
    patch_me_api_me_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MePatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    inspect_invite_api_invites__token__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteInfo"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    accept_invite_api_invites__token__accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_invites_api_admin_invites_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteRow"][];
                };
            };
        };
    };
    create_invite_api_admin_invites_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteCreated"];
                };
            };
        };
    };
    revoke_invite_api_admin_invites__invite_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                invite_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_users_api_admin_users_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserRow"][];
                };
            };
        };
    };
    patch_user_api_admin_users__user_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserRow"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_courses_api_courses_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseCard"][];
                };
            };
        };
    };
    post_course_api_courses_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourseIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseCard"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_course_api_courses__course_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_course_api_courses__course_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_course_api_courses__course_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CoursePatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_lesson_order_api_courses__course_id__lesson_order_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LessonOrderIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_members_api_courses__course_id__members_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MembersOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    invite_member_api_courses__course_id__members_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InviteMemberIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MembersOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_candidates_api_courses__course_id__members_candidates_get: {
        parameters: {
            query: {
                q: string;
            };
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Candidate"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_member_api_courses__course_id__members__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
                user_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    change_role_api_courses__course_id__members__user_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MemberPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MembersOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    my_invites_api_course_invites_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseInviteOut"][];
                };
            };
        };
    };
    accept_invite_api_course_invites__invite_id__accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                invite_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decline_invite_api_course_invites__invite_id__decline_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                invite_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_lessons_api_courses__course_id__lessons_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LessonBatchIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewLessonOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    continue_lesson_api_lessons__lesson_id__continue_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LessonRow"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    continue_course_api_courses__course_id__continue_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reprepare_lesson_api_lessons__lesson_id__reprepare_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LessonRow"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_lesson_api_lessons__lesson_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LessonDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_lesson_api_api_lessons__lesson_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_lesson_api_lessons__lesson_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LessonPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LessonDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_video_api_lessons__lesson_id__video_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_captions_api_lessons__lesson_id__captions_vtt_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_transcript_api_lessons__lesson_id__transcript_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TranscriptOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_frame_api_lessons__lesson_id__frame_get: {
        parameters: {
            query?: {
                ms?: number;
            };
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_progress_api_lessons__lesson_id__progress_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lesson_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProgressIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LessonProgress"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_unit_api_units__unit_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                unit_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UnitDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_continue_api_me_continue_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ContinueCard"][];
                };
            };
        };
    };
    find_unfinished_api_uploads_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResumeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResumeMatch"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_chunk_api_uploads__upload_id__chunks__index__put: {
        parameters: {
            query?: never;
            header: {
                "x-chunk-sha256": string;
            };
            path: {
                upload_id: number;
                index: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/octet-stream": string;
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    complete_upload_api_uploads__upload_id__complete_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                upload_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_upload_api_uploads__upload_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                upload_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_practice_api_practice__item_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PracticeState"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_draft_api_practice__item_id__draft_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DraftIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_draft_api_practice__item_id__draft_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reveal_hint_api_practice__item_id__hints_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HintsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_attempt_api_practice__item_id__attempts_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_post_attempt_api_practice__item_id__attempts_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AttemptOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_attempt_api_attempts__attempt_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attempt_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AttemptOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    regrade_attempt_api_attempts__attempt_id__regrade_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attempt_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AttemptOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revise_attempt_api_attempts__attempt_id__revise_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attempt_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DraftOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_attempt_image_api_attempts__attempt_id__images__index__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attempt_id: number;
                index: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_variant_api_practice__item_id__variants_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PracticeItemOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_unit_practice_api_units__unit_id__practice_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                unit_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PracticeItemOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_solution_api_practice__item_id__solution_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolutionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_mistakes_api_mistakes_get: {
        parameters: {
            query?: {
                course?: number | null;
                subject?: string | null;
                mastered?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MistakesOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_due_api_mistakes_due_get: {
        parameters: {
            query?: {
                course?: number | null;
                subject?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MistakeOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_mistake_api_practice__item_id__mistake_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MistakeMark"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_mistake_api_practice__item_id__mistake_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MistakeMark"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_questions_api_units__unit_id__questions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                unit_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuestionOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ask_api_units__unit_id__questions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                unit_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuestionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuestionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_question_api_questions__question_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                question_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuestionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_question_api_questions__question_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                question_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_question_api_questions__question_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                question_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuestionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_course_documents_api_courses__course_id__documents_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_document_api_courses__course_id__documents_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewDocumentIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewDocumentOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_document_api_courses__course_id__documents__document_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: number;
                document_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    my_documents_api_documents_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentRow"][];
                };
            };
        };
    };
    get_file_api_documents__document_id__file_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_page_image_api_documents__document_id__pages__page_no__png_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: number;
                page_no: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_documents_api_courses__course_id__documents_search_get: {
        parameters: {
            query: {
                q: string;
            };
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PageHit"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_document_api_documents__document_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentRow"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_api_search_get: {
        parameters: {
            query: {
                q: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchResults"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_subjects_api_subjects_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SubjectOut"][];
                };
            };
        };
    };
    get_model_api_settings_model_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSettings"];
                };
            };
        };
    };
    put_model_api_settings_model_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSettings"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_model_api_settings_model_test_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelTestIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelTestOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_backup_api_settings_model_backups_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BackupTestIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelTestOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_backup_api_settings_model_backups__backup_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                backup_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSettings"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    order_backups_api_settings_model_backups_order_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BackupOrderIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSettings"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_network_api_settings_network_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NetworkOut"];
                };
            };
        };
    };
    put_network_api_settings_network_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NetworkIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NetworkOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_usage_api_usage_get: {
        parameters: {
            query?: {
                range?: "7d" | "30d" | "month";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UsageOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_local_models_api_local_models_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocalModelsOut"];
                };
            };
        };
    };
    download_local_model_api_local_models__name__download_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocalModelsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_local_model_api_local_models__name__pause_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocalModelsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_local_model_api_local_models__name__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocalModelsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_device_api_local_models_device_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeviceIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocalModelsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
